#!/usr/bin/env python3
"""Todo gesto que MEXE na máquina do usuário declara isso — e a árvore confere.

A LISTA FICOU PARA TRÁS DE UMA CURA QUATRO VEZES, e a quarta foi maior que as
três primeiras:

1. `rodape.salvar` — a lista tinha sido montada sobre a frase *"é o único gesto
   desta leva que escreve"*, e a frase era falsa: `a03_gatilhos.guardar` também
   gravava. A régua anunciou `pulados: salvar` e deixou para trás um
   `profile_salvo arquivo=meu_perfil.json`;
2. `08-conexoes.ignorar` — o ⊘ dispensava uma ORDEM DE SERVIÇO de quem usa a cada
   volta, e o Check-up perdia uma das duas linhas que acusam nesta máquina;
3. `editor.estilo` — ensinado a gravar na leva das nove
   pendências, e não acrescentado aqui no mesmo commit;
4. **a ABA 07 INTEIRA** — achado pela `STEAM-INPUT-01` em 06/09/2026. Não era
   uma porta esquecida: eram OITO, e nenhuma estava em `ESCREVEM`. A régua deu
   verde sobre `tirar-daqui`, `voltar-a-usar`, `nao-perguntar`,
   `voltar-a-perguntar`, `consertar`, `consertar-fechando-a-steam`,
   `este-jogo-nao-funciona` e `deixar-tudo-pronto` — o último reescreve a linha
   de lançamento de TODOS os jogos do usuário.

**O ESTRAGO É REAL E É NA MÁQUINA DO USUÁRIO.** A régua de clique roda com o daemon
vivo e o perfil do usuário em disco: um gesto que grava e não está protegido faz o
produto escolher o estilo de jogo do usuário, trocar a regra de um perfil, marcar
um jogo do usuário ou dispensar um achado do Check-up — para provar que sabe clicar.

O QUE MUDOU EM 06/09/2026 (`ONDA3-GESTO-DECLARA-01`)
-----------------------------------------------------
`hefesto_vivo.PERIGOSOS` **deixou de ser digitada**: cada gesto declara no
próprio decorador o que muda — `@gesto(…, grava="save_profile")` — e a lista é
`pacotes.perigosos()`. Quem escreve o gesto passou a poder fechar o próprio
contrato, que era a raiz das quatro repetições: as duas linhas moravam em
arquivos que a sprint da aba tinha no `nao_toca`.

**E ESTA RÉGUA MUDOU DE PAPEL.** Não é mais a lista — é o CONFERENTE, e
cobra as DUAS direções:

* **grava e não declarou** → reprova nomeando. É o buraco que a derivação
  sozinha NÃO fecha: quem esquece a linha também esquece o `grava=`. A árvore é
  a segunda fonte, e é independente de propósito;
* **declarou e a árvore não acha** → reprova também. Sem isso a declaração vira
  ruído e a régua de clique perde cobertura de graça — um botão protegido é um
  botão que ninguém prova.

O QUE A RÉGUA MEDE, e por que a lista de PORTAS continua escrita à mão
------------------------------------------------------------------
A régua LÊ o fonte de cada gesto registrado e pergunta se ele chama alguma coisa
que grava (``save_profile``, ``gravar_e_reaplicar``, ``machine.declare``…).

**A conta é por ÁRVORE, não por texto:** procurar `save_profile` no fonte
casaria a docstring de quem só o MENCIONA — e é a forma que esta casa mais paga.

**E DERIVAR `ESCREVEM` DAS FOLHAS FOI MEDIDO E RECUSADO** — 06/09/2026, duas
voltas. A ideia era seguir as chamadas ATRAVÉS dos módulos até primitivas de
persistência (`write_text`, `open(…,"w")`, `unlink`) e assim nunca mais precisar
lembrar de um nome. As duas voltas saíram falsas nas duas direções:

* com `mkdir` entre as folhas, **47 de 105 gestos** acusam — quase todos por
  `utils.xdg_paths.*_dir → mkdir`, que é a porta de toda LEITURA de configuração;
* sem ele, sobram 28 — e agora **faltam 24** que esta régua já pegava
  (`05-vibracao·forca`, `08-conexoes·ignorar`, `06-navegacao·vel-cursor`…),
  enquanto `10-perfis·recarregar` e `*·aplicar` continuam acusados por
  `profiles.loader.migrate_default_profile_name`, que roda na LEITURA.

O caminho até o disco passa, em quase todo gesto, por algo que garante a pasta
ou migra o nome do perfil ao ler. Separar leitura de escrita ali exigiria
interpretar argumentos e ramos — escrever um interpretador, que é a linha que o
teto de `_FUNDO` já recusa a cruzar. **Os nomes ficam escritos, e a régua que os
cobra é a de cima: um nome que falte aparece como gesto SEM declaração.**
"""

from __future__ import annotations

import ast
import inspect
import textwrap

import pytest

ESCREVEM = {
    "save_profile",
    "gravar_e_reaplicar",
    "_gravar",
    "_gravar_a_forca",
    "_gravar_so_o_gatilho",
    "gravar_pelo_gesto",
    "voltar_ao_do_computador",
    "voltar_o_computador_ao_de_fabrica",
    "guardar_meus_efeitos",
    "machine_declare",
    "freestyle_set",
    "save_freestyle_ligado",
    "dar_nome_ao_adaptador",
    "declarar_a_ligacao",
    "declarar_a_velocidade",
    "declarar_o_extensor",
    "declarar_o_aparelho",
    "declarar_o_lugar_da_entrada",
    "voltar_ao_automatico",
    "dar_nome_a_entrada",
    "trocar_as_entradas",
    "ensinar_a_entrada",
    "guardar_ordem_dos_adaptadores",
    "escrever_propriedade",
    "esquecer_o_pareamento",
    "responder",
    "nao_alcanco",
    "mic_canal_set_detalhado",
    "mira_set_detalhado",
    "rumble_motores_set",
    "rumble_policy_set_checked",
    "set_text",
    "marcar_jogo_sem_wrapper",
    "desmarcar_jogo_sem_wrapper",
    "reparar_ou_adiar",
    "add_appid_to_steam_input_allowlist",
    "remove_appid_from_steam_input_allowlist",
    "a_vontade",
    "garantir_ponte",
    "garantir_fora_da_lista_desligado",
    "apply_wrapper_to_all_games",
    "with_steam_closed",
    "delete_profile",
    "restaurar_do_historico",
    "_systemctl",
    "curar_todos",
    "gravar_camadas_da_steam_fora",
    "escolher_a_bandeja",
    "escolher_a_janela_ao_entrar",
    "tirar",
    "criar_para_o_jogo",
    "_ligar_ou_desligar_a_modificacao",
    "_instalar_a_modificacao",
    "_mexer_na_modificacao",
    "_criar_o_css_da_modificacao",
    "_importar_na_modificacao",
    "_exportar_o_tema",
    "_tirar_da_modificacao",
    "_guardar_a_opcao_da_modificacao",
    "_guardar_a_chave_da_modificacao",
    "_curar_o_impedimento",
    "_gravar_a_memoria_do_jogo",
    "mudar_a_escolha",
    "_levar_o_layout",
    "_ao_padrao_da_opcao",
    "gravar_a_marca",
    "mapear_gravar",
    "anotar_sem_resposta",
    "buscar_o_perfil_da_comunidade",

}

METODOS_QUE_ESCREVEM = {
    "machine.declare",
    "gamepad.mask.set",
    "profile.save",
    "freestyle.set",
    "radio.mover",
    "radio.ponte.ligar_aqui",
    "radio.busca.set",
    "radio.dispensar",
    "desktop.status.set",
    "navegacao.interna.set",
    "navegacao.big_picture.set",
    "motion.calibrate",
    "motion.rampa",
    "perfil.ativacao.set",
    "perfil.analogicos.set",
    "mira.set",
}

_CHAMAM_O_METODO = ("chamar", "chamar_detalhado", "resultado")


ISENTOS: dict[tuple[str, str], str] = {
    ("08-conexoes.html", "sala-altura"):
        "`machine.declare` idempotente: um dos TRÊS medidos por nome em "
        "03/09/2026, e a medição está citada acima",
    ("08-conexoes.html", "sala-visada"):
        "idem — o segundo dos três daquela volta",
    ("09-sistema.html", "perfil-da-mesa"):
        "idem: o clique manda o valor que a tela já exibe",
}


FORA_DA_ARVORE: dict[tuple[str, str], str] = {
    ("*", "atualizacoes-atualizar"):
        "solta a fila do atualizador num processo fora da janela (`atualizador.soltar`): o "
        "perigo é instalar peças e reiniciar o serviço, e quem grava é o processo, não o gesto",
    ("*", "atualizacoes-tentar"):
        "idem: solta de novo, num fio que espera a fila de agora, as peças que falharam",
    ("*", "atualizacoes-continuar"):
        "idem: solta de novo a fila parada com as peças que não terminaram",
    ("*", "atualizacoes-fechar-a-steam"):
        "grava o pedido no runtime, e quem fecha a Steam é o processo da fila",
    ("*", "atualizacoes-registro-salvar"):
        "copia o registro da atualização para a pasta de downloads de quem usa: arquivo novo, "
        "nada do produto muda",
    ("*", "atualizacoes-confirmar-o-reinicio"):
        "o «Reiniciar» da pergunta pede o reinício ao logind (`systemctl reboot`): o perigo é o "
        "computador reiniciar, e isso não é chamada de função do produto",
    ("*", "atualizacoes-pagina"):
        "a versão da linha abre no navegador, pelo `xdg-open`, a página da versão que a "
        "conferência traz: nada do produto muda, mas uma janela nasce na tela de quem usa",
    ("*", "voltar-a-anterior"):
        "volta a peça pelo passo `voltar` do registro do atualizador (Proton, MangoHud, umu, "
        "Python, kernel), que a árvore não alcança pelo nome: é campo de um `Peca`",
    ("08-conexoes.html", "mapear-gravar"):
        "grava o nome e o lugar da porta da vez no `maquina.json` de quem usa pelo "
        "`MapearAsPortas.gravar` do dono do mapa (`entrada_a_entrada.o_mapa()`, "
        "A-08-UM-MAPEAR-SO-01): é método de um objeto devolvido por função, e a "
        "árvore só desce por ajudante chamado pelo nome",
    ("01-jogar.html", "modo-navegacao"):
        "liga o mouse emulado pelo arranjo do perfil ativo (`desktop.arranjo."
        "apply`); o perigo é o CURSOR andando na tela de quem usa, e cursor não é "
        "chamada de função. E ele GRAVA a seção `mode` do perfil ativo: desde "
        "29/09/2026 (O-MODO-SE-GRAVA-ONDE-ELE-MUDA-01) quem grava é o daemon, "
        "pelo `desktop.arranjo.apply` à mão, e o método sai da tabela do plano "
        "(`_plano_do_chip`), onde a árvore não o vê pelo nome",
    ("01-jogar.html", "touchpad"):
        "o `sensor.set` grava `sensores.touchpad` no perfil que vale pelo daemon "
        "(`gravar_pelo_gesto`, A-ABA-CONTROLES-DO-TODO-01, 15/10/2026); a porta da "
        "interface, `sensor_set_detalhado`, é a mesma do giro, que mora em "
        "`GRAVAM_SEM_DECLARAR` e por isso não entra em `ESCREVEM`",
    ("01-jogar.html", "hefesto"):
        "grava a seção `mode` do perfil ativo pelo daemon: o `native.mode.set` "
        "e o `gamepad.emulation.set` à mão saem da tabela do plano "
        "(`_plano`/`plano_do_modo`), onde a árvore não os vê pelo nome",
    ("01-jogar.html", "modo-dualsense"):
        "grava o caminho na seção `mode` do perfil ativo pelo daemon: o "
        "`gamepad.emulation.set` à mão sai da tabela do plano "
        "(`_plano_do_chip`), onde a árvore não o vê pelo nome",
    ("01-jogar.html", "modo-xbox"):
        "grava o caminho `xbox` na seção `mode` do perfil ativo pelo daemon, "
        "pela mesma porta do «Sony DualSense», fora da vista da árvore",
    ("01-jogar.html", "modo-nintendo"):
        "grava o modo `nintendo` na seção `mode` do perfil ativo pelo daemon, "
        "pela mesma porta do «Sony DualSense», fora da vista da árvore",
    ("09-sistema.html", "correcoes-automaticas"):
        "escreve o arquivo do interruptor do guarda do jogo novo (`_guardar_o_interruptor`, "
        "`escrever_inteiro` sobre o caminho de `vigia_do_jogo_novo`) e, no duplo clique, "
        "reaplica o Steam Input, os lançadores, o Vulkan e o Proton fixado por ajudantes que "
        "a árvore não desce pelo nome; o perigo é o arquivo de configuração de quem usa",
    ("09-sistema.html", "tamanho-da-interface"):
        "grava `interface_escala` na pasta de configuração de quem usa por "
        "`guardar_o_tamanho` (`Path.replace` de um temporário); o escritor é do próprio "
        "pacote e a árvore só nomeia as portas do daemon e do perfil",
    ("09-sistema.html", "salvar-registro"):
        "grava o texto do painel, mascarado, no arquivo que quem usa escolhe pelo seletor "
        "(`Path.write_text` sobre o caminho devolvido pela ponte); o destino é de quem usa",
    ("09-sistema.html", "copiar-registro"):
        "põe o texto na área de transferência de quem usa pelo `Gtk.Clipboard`, dentro "
        "de um `GLib.idle_add` — a chamada mora numa função aninhada, e o perigo "
        "é apagar o que quem usa tinha copiado, que nenhuma porta de disco nomeia",
    ("08-conexoes.html", "teste-copiar"):
        "põe a ficha do teste na área de transferência de quem usa pela moldura "
        "(`utils/area_de_transferencia.por`) — o perigo é apagar o que quem usa tinha "
        "copiado, que nenhuma porta de disco nomeia",
    ("07-lancadores.html", "copiar-da-modificacao"):
        "põe o texto que o estado da extensão dá à ação na área de transferência de quem usa "
        "pela moldura (`utils/area_de_transferencia.por`) — o perigo é apagar o que quem usa "
        "tinha copiado, que nenhuma porta de disco nomeia",
    ("08-conexoes.html", "diagnostico-copiar"):
        "põe o resultado do diagnóstico na área de transferência de quem usa pela moldura "
        "(`utils/area_de_transferencia.por`) — o perigo é apagar o que quem usa tinha "
        "copiado, que nenhuma porta de disco nomeia",
    ("*", "menu-desligar"):
        "chama o `parar-ou-retomar` da aba Sistema procurado na hora em "
        "`pacotes.GESTOS` (`hefesto_vivo._gesto_do_menu`); o `_systemctl` dele "
        "fica atrás de uma consulta à tabela, onde a árvore não desce",
    ("*", "menu-reiniciar"):
        "chama o `reiniciar` da aba Sistema pela mesma tabela "
        "(`hefesto_vivo._gesto_do_menu`): reinicia o serviço, e a árvore não vê o "
        "`_systemctl` por trás da consulta",
    ("*", "menu-fechar"):
        "fecha a janela pelo `GLib.idle_add` do `JanelaDaAba.fechar` guardado em "
        "`hefesto_vivo._FECHAR_A_JANELA`; a régua de clique que o acionasse "
        "fecharia a própria janela que mede",
    ("07-lancadores.html", "abrir-a-configuracao-do-lancador"):
        "a engrenagem da extensão de lançador roda o `lancador.configuracao` do manifesto "
        "fora da caixa (`subprocess.Popen`, A-ENGRENAGEM-DO-LANCADOR-ABRE-A-CONFIGURACAO-DELE-01, "
        "29/11/2026): o perigo é um programa abrindo na sessão de quem usa, e isso não é "
        "chamada a uma porta de disco",
}


def _gestos_registrados():
    """O registro do produto, chaveado por (página, nome) — nunca digitado.

    O `hefesto_vivo` entra junto: é ele que registra os gestos do menu do botão direito.
    """
    from hefesto_dualsense4unix.interface import hefesto_vivo, pacotes  # noqa: F401

    return dict(pacotes.GESTOS)


def com_a_secao(tabela: dict[tuple[str, str], str],
                registrados: dict[tuple[str, str], object]) -> dict[tuple[str, str], str]:
    """A tabela e o MESMO gesto registrado noutra página (a seção Controles também na Jogar)."""
    def _fn(chave: tuple[str, str]) -> object:
        return getattr(registrados.get(chave), "__wrapped__", chave)

    return {**tabela, **{outra: razao for chave, razao in tabela.items()
                         for outra in registrados
                         if outra[1] == chave[1] and _fn(outra) is _fn(chave)}}


def _declaracoes():
    """O que cada gesto DECLAROU com `grava=` — a fonte de `PERIGOSOS`."""
    from hefesto_dualsense4unix.interface import hefesto_vivo, pacotes  # noqa: F401

    return dict(pacotes.GESTOS_QUE_MEXEM)


_FUNDO = 2


def _portas(fn, _visto: frozenset[str] = frozenset(),
            _fundo: int = _FUNDO) -> set[str]:
    """TODAS as portas de escrita que este gesto alcança, ou um conjunto vazio."""
    try:
        fonte = inspect.getsource(fn)
        arvore = ast.parse(textwrap.dedent(fonte))
    except (OSError, SyntaxError, TypeError):  # pragma: no cover
        return set()

    modulo = inspect.getmodule(fn)
    achadas: set[str] = set()
    a_descer: list[str] = []

    for no in ast.walk(arvore):
        if not isinstance(no, ast.Call):
            continue
        nome = (no.func.id if isinstance(no.func, ast.Name)
                else no.func.attr if isinstance(no.func, ast.Attribute) else "")
        if nome in ESCREVEM:
            achadas.add(nome)
            continue
        if nome in _CHAMAM_O_METODO and no.args:
            alvo = no.args[0]
            if isinstance(alvo, ast.Constant) and alvo.value in METODOS_QUE_ESCREVEM:
                achadas.add(str(alvo.value))
                continue
        if (
            _fundo > 0
            and isinstance(no.func, ast.Name)
            and nome not in _visto
            and modulo is not None
            and callable(getattr(modulo, nome, None))
        ):
            a_descer.append(nome)

    visto = _visto | {getattr(fn, "__name__", "")} | set(a_descer)
    for nome in a_descer:
        achadas |= _portas(getattr(modulo, nome), visto, _fundo - 1)
    return achadas


def _escreve(fn) -> str:
    """Uma porta, para a mensagem de erro. `""` quando a árvore não acha nada."""
    achadas = _portas(fn)
    return sorted(achadas)[0] if achadas else ""


def test_todo_gesto_que_escreve_declara_grava() -> None:
    """DIREÇÃO A — a que faltou quatro vezes: grava e não declarou."""
    declarados = _declaracoes()
    isentos = com_a_secao(ISENTOS, _gestos_registrados())
    desprotegidos = []
    for (pagina, nome), fn in sorted(_gestos_registrados().items()):
        portas = _portas(fn)
        if not portas or (pagina, nome) in declarados:
            continue
        if (pagina, nome) in isentos:
            continue
        desprotegidos.append(
            f"{pagina}·{nome} (escreve por `{sorted(portas)[0]}`)")

    assert not desprotegidos, (
        "gesto(s) que ESCREVEM e a régua de clique vai acionar sozinha:\n  "
        + "\n  ".join(desprotegidos)
        + "\n\nDeclare a porta no PRÓPRIO decorador — `@gesto(…, "
          'grava="save_profile")` —, NO MESMO COMMIT que o ensinou a gravar. '
          "Sem isso, a próxima volta da régua escreve no perfil de quem usa para "
          "provar que sabe clicar.")


def test_toda_declaracao_a_arvore_confirma() -> None:
    """DIREÇÃO B — declarou e a árvore não acha."""
    registrados = _gestos_registrados()
    assinados = com_a_secao(FORA_DA_ARVORE, registrados)
    mentiras = []
    for (pagina, nome), declarado in sorted(_declaracoes().items()):
        fn = registrados.get((pagina, nome))
        assert fn is not None, (
            f"declaração de gesto inexistente: {pagina}·{nome} — impossível "
            "pelo decorador, logo alguém escreveu em `GESTOS_QUE_MEXEM` à mão")
        if " " in declarado:
            if (pagina, nome) not in assinados:
                mentiras.append(
                    f"{pagina}·{nome} declarou por FRASE ({declarado!r}) e não "
                    "está em `FORA_DA_ARVORE`")
            continue
        portas = _portas(fn)
        if declarado not in portas:
            mentiras.append(
                f"{pagina}·{nome} declara `grava={declarado!r}` e a árvore acha "
                f"{sorted(portas) or 'NADA'}")

    assert not mentiras, (
        "declaração(ões) que a árvore não confirma:\n  " + "\n  ".join(mentiras)
        + "\n\nOu o gesto deixou de gravar (tire o `grava=` e devolva a "
          "cobertura), ou a porta mudou de nome (acerte o `grava=` e, se o "
          "nome for novo, acrescente-o a `ESCREVEM`), ou o perigo não é uma "
          "chamada (declare por frase e assine em `FORA_DA_ARVORE`).")


def test_a_regua_acha_alguma_escrita() -> None:
    """Guarda de vacuidade: se a régua não achar NENHUM gesto que escreve, morreu."""
    achados = {f"{p}·{n}": sorted(_portas(fn))
               for (p, n), fn in _gestos_registrados().items() if _portas(fn)}
    assert len(achados) >= 3, (
        f"a régua só achou {len(achados)} gesto(s) que escrevem — os nomes de "
        f"`ESCREVEM` provavelmente mudaram no produto: {achados}")


DE_FORA_DO_PRODUTO = {"set_text": "`Gtk.TextBuffer.set_text`/`Gtk.Label.set_text`, da GTK"}


def test_todo_nome_que_escreve_existe_no_produto() -> None:
    """Nome que saiu do produto e ficou aqui casa uma chamada nova de mesmo nome e não protege nada.

    19/10/2026: `remove_dismissed_appid`, `add_dismissed_appid`, `adicionar` e `tirar_do_disco`
    saíram com a 07 antiga e ficaram na lista. MORDIDA (executada): um nome que não existe de
    volta a `ESCREVEM` reprova aqui.
    """
    assert _sem_funcao_no_produto(ESCREVEM) == []


def _sem_funcao_no_produto(nomes: set[str]) -> list[str]:
    import pathlib

    raiz = pathlib.Path(__file__).resolve().parents[2] / "src"
    definidas = {no.name for arq in raiz.rglob("*.py")
                 for no in ast.walk(ast.parse(arq.read_text(encoding="utf-8")))
                 if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef))}
    return sorted(n for n in nomes if n not in definidas and n not in DE_FORA_DO_PRODUTO)


def test_a_regua_dos_nomes_morde() -> None:
    assert _sem_funcao_no_produto(ESCREVEM | {"remove_dismissed_appid"}) == [
        "remove_dismissed_appid"]


def test_a_lista_nao_protege_gesto_que_nao_existe() -> None:
    """E o outro lado: um nome errado em `PERIGOSOS` protege NADA."""
    from hefesto_dualsense4unix.interface import pacotes
    from hefesto_dualsense4unix.interface.hefesto_vivo import PERIGOSOS

    registrados = set(_gestos_registrados())
    fantasmas = [
        f"{p}·{n}" for (p, n) in PERIGOSOS
        if p != "*" and (p, n) not in registrados
    ]
    assert not fantasmas, (
        "entrada(s) de `PERIGOSOS` que não casam gesto nenhum — protegem "
        f"nada:\n  {fantasmas}")
    assert set(PERIGOSOS) == pacotes.perigosos(), (
        "`hefesto_vivo.PERIGOSOS` divergiu de `pacotes.perigosos()` — alguém "
        "voltou a digitar a lista, e a digitada é a que chega atrasada")


@pytest.mark.parametrize("nome", ["editor.estilo"])
def test_o_da_leva_das_nove_esta_protegido(nome: str) -> None:
    """O que o conferente pegou, nomeado — para a regressão ter nome."""
    from hefesto_dualsense4unix.interface.hefesto_vivo import PERIGOSOS

    assert ("10-perfis.html", nome) in set(PERIGOSOS), (
        f"`{nome}` saiu de PERIGOSOS. Ele grava no perfil de quem usa desde a leva "
        "das nove pendências de 03/09/2026.")


@pytest.mark.parametrize("nome", [
    "adicionar-lancador", "procurar-o-arquivo", "criar-perfil-do-jogo",
])
def test_as_portas_da_aba_07_estao_protegidas(nome: str) -> None:
    """A quarta repetição, nomeada — para a regressão ter nome.

    A `STEAM-INPUT-01` mediu que a régua era cega para a aba INTEIRA. Estas
    escrevem em arquivos DO USUÁRIO: o lançador declarado no `maquina.json` e o
    perfil novo. As seis da aba antiga (a lista de exclusão, o atalho por jogo e o
    perfil pela escolha) saíram com a janela em 18/10/2026.
    """
    from hefesto_dualsense4unix.interface.hefesto_vivo import PERIGOSOS

    assert ("07-lancadores.html", nome) in set(PERIGOSOS), (
        f"`{nome}` saiu de PERIGOSOS — é uma das portas da aba 07 que a "
        "régua não enxergava até 06/09/2026.")


def test_toda_isencao_aponta_um_gesto_e_tem_razao() -> None:
    """Isenção sem razão é ponto cego com nome bonito."""
    registrados = set(_gestos_registrados())
    declarados = _declaracoes()
    for tabela, rotulo in ((ISENTOS, "isenção"), (FORA_DA_ARVORE, "assinatura")):
        fantasmas = [f"{p}·{n}" for (p, n) in tabela if (p, n) not in registrados]
        assert not fantasmas, f"{rotulo}(ões) para gesto inexistente: {fantasmas}"

        sem_razao = [f"{p}·{n}" for (p, n), r in tabela.items()
                     if len(r.strip()) < 30]
        assert not sem_razao, (
            f"{rotulo}(ões) sem razão medida: {sem_razao}. Escreva o que foi "
            "medido e quando — quem ler daqui a um mês precisa poder conferir.")

    nos_dois = sorted(set(ISENTOS) & set(FORA_DA_ARVORE))
    assert not nos_dois, f"gesto(s) isentos E assinados ao mesmo tempo: {nos_dois}"
    isentos_declarados = sorted(p for p in ISENTOS if p in declarados)
    assert not isentos_declarados, (
        f"gesto(s) isentos que declaram `grava=`: {isentos_declarados}. A "
        "isenção existe para NÃO proteger; declarar protege. Escolha uma.")


def test_a_isencao_nao_alcanca_o_que_grava_valor_novo() -> None:
    """A lista de isentos não pode crescer para dentro do perigo."""
    from hefesto_dualsense4unix.interface.hefesto_vivo import PERIGOSOS

    assert ("08-conexoes.html", "ignorar") not in ISENTOS, (
        "o ⊘ da Conexões foi isentado: ele dispensa uma ORDEM DE SERVIÇO de quem usa, "
        "e o Check-up perde a linha para sempre — `ordens_da_mesa.ordens_novas` "
        "só a devolve se os cabos mudarem")
    assert ("08-conexoes.html", "ignorar") in set(PERIGOSOS), (
        "o ⊘ saiu de PERIGOSOS — foi o defeito medido em 03/09/2026")


def test_a_regua_desce_pelo_ajudante_do_mesmo_modulo() -> None:
    """A MORDIDA QUE FALTAVA — e existe porque a outra não pegou.

    Arrancar a descida (fazer `_portas` ler UM nível só, como era antes de
    04/09/2026) não derrubava régua nenhuma: as entradas a mais em `PERIGOSOS`
    passavam a ser apenas inúteis, e nada reclama de proteção sobrando. Ou
    seja, a cura podia ser desfeita em silêncio — que é a definição de cura sem
    régua.

    Aqui a profundidade é medida DIRETAMENTE, no herdeiro do caso que a
    revelou: o gesto `08-conexoes·adaptador-renomear` (era `renomear-adaptador`
    até 23/09/2026, TRANSPLANTE-DA-SECAO-01) não chama `dar_nome_ao_adaptador`;
    ele chama `_gravar_o_nome`, do mesmo arquivo, e é o ajudante que grava no
    disco do usuário.
    """
    gestos = _gestos_registrados()
    fn = gestos[("08-conexoes.html", "adaptador-renomear")]

    assert "dar_nome_ao_adaptador" in _portas(fn), (
        "a régua parou de descer pelos ajudantes do módulo: voltou a ler "
        "só o corpo do gesto, e é assim que o nome do adaptador ficou "
        "desprotegido até 04/09/2026."
    )
    fonte = inspect.getsource(fn)
    assert "dar_nome_ao_adaptador(" not in fonte.split('"""')[-1], (
        "o gesto passou a chamar a porta DIRETAMENTE; este caso deixou de "
        "provar a descida. Escolha outro gesto que grave por ajudante."
    )
