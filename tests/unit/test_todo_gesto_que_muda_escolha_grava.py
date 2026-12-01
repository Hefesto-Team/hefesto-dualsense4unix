"""Todo gesto que muda uma escolha do usuário grava no clique — ou diz por que não é escolha."""
from __future__ import annotations

import ast
import inspect
import pathlib

import pytest

from tests.conftest import exigir_gi_real

exigir_gi_real("importa o `hefesto_vivo`, o piloto, que é moldura e carrega o GTK")

from hefesto_dualsense4unix.interface import pacotes
from hefesto_dualsense4unix.interface import hefesto_vivo  # noqa: F401
from tests.unit import test_todo_gesto_que_grava_esta_protegido as protegido

Chave = tuple[str, str]

GRAVAM_SEM_DECLARAR: dict[Chave, str] = {
    ("01-jogar.html", "sensor"):
        "`sensor.set`: o daemon grava `ControllerOverrides.sensores` no perfil "
        "que vale (`_handle_sensor_set` → `save_profile`); a outra ponta é "
        "conferida em `test_o_sensor_grava_pelo_daemon`",
    ("10-perfis.html", "ordenar"):
        "a ordem da lista vai ao `gui_preferences.json` de quem usa, o arquivo da "
        "janela (`_prefs`); nenhum perfil nem aparelho muda",
    ("10-perfis.html", "largura-da-coluna"):
        "a largura da coluna vai ao `gui_preferences.json` de quem usa, o arquivo da "
        "janela (`_prefs`); nenhum perfil nem aparelho muda",
}

_RASCUNHO_DO_MAPA = (
    "rascunho da tela: a escolha espera o «Guardar» do mapa do controle, que "
    "declara `grava=`; gravar a cada clique salvaria meia escolha")
_LACO_DO_MAPEAR = (
    "tela do «Mapear entrada a entrada»: as fases do laço; cada resposta "
    "grava no gesto de quem usa (`responder`, `nao_alcanco`, que declaram `grava=`)")
_PERGUNTA_DO_HUB = (
    "tela: abre ou fecha a pergunta do hub (`perguntando_o_hub`); quem liga "
    "o hub e grava o mapa é o «Gravar» de quem usa (`novo-hub-gravar`), que declara `grava=`")
_PERGUNTA_DO_RADIO = (
    "abre a pergunta do rádio; quem muda o pareamento é a confirmação de quem usa, "
    "que declara `grava=`")

ATOS: dict[Chave, str] = {
    ("*", "bv-ir"):
        "tela: um número da trilha dos primeiros passos leva àquele passo; o das entradas abre o "
        "Mapear da Conexões, que só olha as entradas",
    ("*", "bv-voltar"):
        "tela: o passo anterior dos primeiros passos; nada se grava",
    ("*", "bv-calada"):
        "tela: o porquê da entrada que não responde, na mesma janela; nada se grava",
    ("*", "bv-tentar"):
        "tela: de volta a esperar o controle na entrada; nada se grava",
    ("*", "bv-medir"):
        "tela: abre por cima da página dos primeiros passos a janela que mede as entradas; "
        "o Mapear só olha, e gravar é o «Salvar», que declara",
    ("*", "bv-fechar-entradas"):
        "tela: fecha a janela das entradas e para o Mapear; nada se grava",
    ("*", "atualizacoes-abrir"):
        "tela: abre a pergunta das atualizações e refaz a conferência velha em fundo; "
        "nenhuma escolha muda",
    ("09-sistema.html", "correcoes-do-sistema"):
        "tela: a linha do Status que diz a cura desfeita abre a pergunta das atualizações; "
        "nenhuma escolha muda",
    ("*", "atualizacoes-anteriores"):
        "tela: mostra as versões anteriores de cada peça; voltar é outro gesto, que declara",
    ("*", "atualizacoes-lista"):
        "tela: da lista das anteriores de volta à pergunta; nada se grava",
    ("*", "atualizacoes-fechar"):
        "tela: fecha a caixa; o fim fechado se marca visto no andamento, que não é escolha",
    ("*", "atualizacoes-parar"):
        "ato: pede à fila que pare entre duas etapas; nenhuma escolha de quem usa muda",
    ("*", "atualizacoes-registro"):
        "tela: mostra o registro desta atualização dentro da caixa; nada se grava",
    ("*", "atualizacoes-registro-voltar"):
        "tela: do registro de volta ao andamento; nada se grava",
    ("*", "atualizacoes-registro-copiar"):
        "ato: põe o registro na área de transferência; nada se grava",
    ("*", "atualizacoes-reiniciar-o-computador"):
        "tela: abre a pergunta do reinício; quem reinicia é o «Reiniciar» da pergunta, que declara",
    ("*", "atualizacoes-nao-reiniciar"):
        "tela: fecha a pergunta do reinício e a caixa volta ao fim; nada se grava",
    ("calibrar-sensores.html", "calibrar-sinal"):
        "ato: lê o giro da peça por 3 s e diz se o sentido bateu; nada se grava "
        "(A-CALIBRAR-MEDE-O-QUE-A-MIRA-USA-01)",
    ("03-gatilhos.html", "sentir"):
        "ato: toca o efeito da área de criar nos gatilhos do controle e devolve o que ele "
        "recebia antes; nenhuma escolha de quem usa muda (A-ABA-GATILHOS-DO-TODO-01)",
    ("*", "aplicar"):
        "ato: manda o perfil do disco aos controles e não muda escolha "
        "nenhuma (`D-2709-O-SALVAR-LE-O-PERFIL`)",
    ("06-navegacao.html", "ac-liga"):
        "tela: o chip e a chave da janela Acessibilidade só mexem no rascunho que a janela "
        "pinta; quem grava é o «Guardar» (`ac-guarda`), que declara `grava=`",
    ("06-navegacao.html", "ac-passo"):
        "tela: os passos de menos e de mais da janela Acessibilidade só mexem no rascunho; "
        "quem grava é o "
        "«Guardar» (`ac-guarda`), que declara `grava=`",
    ("06-navegacao.html", "ac-escolhe"):
        "tela: a mão, a curva e o giroscópio da janela Acessibilidade só mexem no rascunho; "
        "quem grava é o «Guardar» (`ac-guarda`), que declara `grava=`",
    ("06-navegacao.html", "ac-escopo"):
        "tela: a chave «Em todo perfil» só diz onde o «Guardar» escreve (no padrão do "
        "computador ou no controle do «Para»); nada se grava no clique",
    ("06-navegacao.html", "ac-padrao"):
        "tela: o «Voltar ao padrão» da janela Acessibilidade enche o rascunho com o de "
        "fábrica; o que vale só muda no «Guardar» (`ac-guarda`)",
    ("06-navegacao.html", "ac-cancela"):
        "tela: o «Cancelar» e o botão de fechar da janela Acessibilidade largam o rascunho; "
        "nada se grava",
    ("*", "exportar"):
        "ato: copia o arquivo do perfil para FORA, onde quem usa escolhe; nenhum "
        "perfil nem aparelho de quem usa muda",
    ("*", "menu-atualizar"):
        "ato: o botão direito manda reler o que o Hefesto lê (`daemon.reload`); "
        "nenhuma escolha de quem usa muda (A-BASE-COMUM-DAS-ABAS-01)",
    ("*", "menu-reconectar"):
        "ato: o botão direito chama o «Reconectar» da aba Jogar (`coop.sync` e "
        "`identity.renumber`); nenhuma escolha muda (19/10/2026)",
    ("*", "escolher-na-fita"):
        "tela: o chip do «Selecionar:» só escolhe qual controle a aba mira "
        "(`hefesto_vivo.ESCOLHA_DA_FITA`); nada de perfil. O «Todos» também devolve o alvo "
        "de saída do serviço a todos (`controller.target.set` com `index: null`), que é "
        "estado do serviço e não escolha guardada",
    ("01-jogar.html", "reconectar"):
        "ato: os jogadores voltam e a numeração se ajeita (`coop.sync`); o que "
        "sobra é o estado da mesa, não um campo de perfil",
    ("01-jogar.html", "mic-retorno"):
        "sessão: o retorno do microfone (ouvir a própria voz) é um teste do "
        "momento, e desligar ou fechar a janela o encerra",
    ("04-iluminacao.html", "player"):
        "sessão da mesa: o número do jogador é de quem segura qual lugar, e o "
        "registro de identidade do daemon é o dono dele — não é campo do perfil",
    ("05-vibracao.html", "testar"):
        "sessão: o teste segura os motores enquanto quem usa olha (o coração da "
        "janela), e nada vai ao perfil — decisão de 15/09",
    ("05-vibracao.html", "parar"):
        "sessão: corta o teste daquele controle e devolve os motores ao jogo; "
        "parar não muda a vibração no jogo — decisão de 15/09",
    ("05-vibracao.html", "testar-haptica"):
        "sessão: o teste «Háptica» toca a vibração fina daquele controle até o "
        "«Parar» (o coração da janela o rebate), e nada vai ao perfil",
    ("mapa-do-controle.html", "escolher-na-fita"):
        "tela: o chip de «Vale para» do mapa só recusa o clique que largaria a edição por "
        "guardar; quem escolhe o controle é o gesto da fita das abas, que ele chama",
    ("mapa-do-controle.html", "mapa-botao"): _RASCUNHO_DO_MAPA,
    ("mapa-do-controle.html", "mapa-cancelar"): _RASCUNHO_DO_MAPA,
    ("mapa-do-controle.html", "mapa-escolher"): _RASCUNHO_DO_MAPA,
    ("mapa-do-controle.html", "mapa-gravar-tecla"): _RASCUNHO_DO_MAPA,
    ("mapa-do-controle.html", "mapa-mover-com"): _RASCUNHO_DO_MAPA,
    ("mapa-do-controle.html", "mapa-nome"): _RASCUNHO_DO_MAPA,
    ("mapa-do-controle.html", "mapa-padrao"): _RASCUNHO_DO_MAPA,
    ("mapa-do-controle.html", "mapa-perfil"): _RASCUNHO_DO_MAPA,
    ("mapa-do-controle.html", "mapa-usar-em"): _RASCUNHO_DO_MAPA,
    ("mapa-do-controle.html", "mapa-sequencia-gravar"):
        "sessão: o daemon ouve o controle até o segundo clique e a faixa de passos é rascunho "
        "da tela; quem grava no perfil é o «Guardar» do mapa, que declara `grava=`",
    ("mapa-do-controle.html", "mapa-sequencia-jeito"): _RASCUNHO_DO_MAPA,
    ("mapa-do-controle.html", "mapa-sequencia-ritmo"): _RASCUNHO_DO_MAPA,
    ("mapa-do-controle.html", "mapa-sequencia-tocar"):
        "sessão: o «Tocar para ouvir» toca a sequência de agora uma vez no pad virtual, sem "
        "guardar nada; quem grava é o «Guardar» do mapa",
    ("07-lancadores.html", "criar-perfil-para-um-jogo"):
        "abre a escolha do jogo; quem grava é o «Criar» de cada linha "
        "(`criar-perfil-do-jogo`), que declara `grava=`",
    ("07-lancadores.html", "configurar-lancador"):
        "tela: abre a janela «Configurar» do lançador (onde está, como entrou e, na Steam, os "
        "impedimentos lidos agora); quem muda algo é o gesto de lá, que declara `grava=`",
    ("07-lancadores.html", "configurar-modificacao"):
        "tela: abre a janela de opções da extensão com o valor de agora; quem grava cada opção "
        "é o gesto de quem usa (`guardar-opcao-da-modificacao`), que declara `grava=`",
    ("07-lancadores.html", "cancelar-modificacao"):
        "tela: o X da janela da extensão fecha e devolve à extensão o modo guardado do "
        "controle livre; nada se grava, porque cada escolha já gravou no seu gesto",
    ("07-lancadores.html", "escolher-o-lancador"):
        "rascunho da janela «Configurar»: o atalho apontado espera o Guardar "
        "(`guardar-lancador`), que declara `grava=`",
    ("07-lancadores.html", "opcao-por-jogo"):
        "tela: o «Para» do topo da janela da extensão troca o jogo cujo valor a janela mostra; "
        "quem grava é o gesto de cada opção (`guardar-opcao-da-modificacao`), que declara `grava=`",
    ("07-lancadores.html", "identificar-lancador"):
        "leitura: esquece o cache, procura o lançador no disco de novo e diz onde ele está",
    ("07-lancadores.html", "controle-vivo-da-modificacao"):
        "tela: o chip de um controle troca o controle que o desenho vivo mostra; só a janela "
        "aberta muda, e nada se grava",
    ("07-lancadores.html", "parar-tudo-da-modificacao"):
        "ato: o serviço publica o gesto «para» só àquela extensão (`mods.parar_tudo`), e os "
        "aparelhos de quem usa vão a zero; o nível e o perfil guardados não mudam",
    ("07-lancadores.html", "acao-da-modificacao"):
        "ato: o serviço leva o clique só àquela extensão (`mods.acao`), e quem age no aparelho é "
        "a extensão; nenhuma escolha guardada muda no Hefesto",
    ("07-lancadores.html", "aba-da-modificacao"):
        "tela: a aba trocada na janela da extensão fica a aberta ao redesenhar e desarma o "
        "Esquecer que esperava o segundo clique; nada se grava",
    ("07-lancadores.html", "mover-o-livre-da-modificacao"):
        "ato: o arrastar do controle livre vai à extensão (`mods.livre`, 20 por segundo); nada "
        "fica guardado",
    ("07-lancadores.html", "arrastar-a-opcao-da-modificacao"):
        "ato: o arrastar de um deslizante vai à extensão (`mods.opcao`, 20 por segundo) "
        "e a extensão aplica na hora; quem grava é o soltar, no `guardar-opcao-da-modificacao`",
    ("07-lancadores.html", "arrastar-a-barra-do-aparelho"):
        "ato: o arrastar da barra de um aparelho vai só àquela extensão (`mods.acao` com o alvo e "
        "`soltou` falso, 20 por segundo), e a extensão aplica na hora; nada se grava no Hefesto",
    ("07-lancadores.html", "soltar-a-barra-do-aparelho"):
        "ato: o soltar da barra de um aparelho vai à extensão (`mods.acao` com `soltou`), e quem "
        "grava o valor é a extensão, no próprio arquivo; nenhuma escolha guardada muda no Hefesto",
    ("07-lancadores.html", "soltar-o-livre-da-modificacao"):
        "ato: o soltar da barra do controle livre vai à extensão com o valor final; nada fica "
        "guardado",
    ("07-lancadores.html", "mensagem-da-pagina-da-modificacao"):
        "ato: a mensagem da página própria vai só àquela extensão (`mods.mensagem`), e a "
        "resposta volta à página; nada se grava no Hefesto",
    ("07-lancadores.html", "ver-impedimentos"):
        "leitura: sonda a Steam de novo e abre a lista dos impedimentos; quem cura é o "
        "«Resolver», que declara `grava=`",
    ("08-conexoes.html", "abrir-adaptador"):
        "tela: abre um adaptador e fecha os outros (o acordeão)",
    ("08-conexoes.html", "aceitar-sugestao"): _PERGUNTA_DO_RADIO,
    ("08-conexoes.html", "aparelho-menu"):
        "tela: abre o menu «⋮» da linha; quem muda o pareamento é o "
        "«Esquecer» de lá, confirmado na pergunta, que declara `grava=`",
    ("08-conexoes.html", "alvo"):
        "sessão: para qual controle as ações de saída miram agora "
        "(`controller.target.set`)",
    ("08-conexoes.html", "cancelar-mudanca"):
        "ato: cancela a pergunta do rádio, e nada muda no pareamento",
    ("08-conexoes.html", "entrada-comecar"): _LACO_DO_MAPEAR,
    ("08-conexoes.html", "entrada-levantar"): _LACO_DO_MAPEAR,
    ("08-conexoes.html", "entrada-parar"): _LACO_DO_MAPEAR,
    ("08-conexoes.html", "entrada-pular"): _LACO_DO_MAPEAR,
    ("08-conexoes.html", "equilibrar-radio"): _PERGUNTA_DO_RADIO,
    ("08-conexoes.html", "escolher-aparelho"):
        "tela: o primeiro tempo do mover, o aparelho na mão de quem usa",
    ("08-conexoes.html", "esquecer-aparelho"): _PERGUNTA_DO_RADIO,
    ("08-conexoes.html", "examinar-portas"):
        "leitura: refaz o exame das portas e a leitura do barramento",
    ("08-conexoes.html", "novo-hub"): _PERGUNTA_DO_HUB,
    ("08-conexoes.html", "novo-hub-cancelar"): _PERGUNTA_DO_HUB,
    ("08-conexoes.html", "receptor-descobrir"):
        "ato: começa e anda o «Descobrir a faixa» (tirar, medir, pôr, medir); a banda achada "
        "só vai ao `maquina.json` no tique que fecha a medida, e não é escolha de quem usa",
    ("08-conexoes.html", "mapear-comecar"): _LACO_DO_MAPEAR,
    ("08-conexoes.html", "mapear-parar"): _LACO_DO_MAPEAR,
    ("08-conexoes.html", "sugerir-alocacao"):
        "leitura: a proposta da central do rádio para este adaptador",
    ("08-conexoes.html", "usar-como-botoes"):
        "tela: abre a janela do acionador com o rascunho da linha; quem grava é o «Guardar» "
        "(`acionador-guardar`), que declara `grava=`",
    ("08-conexoes.html", "acionador-nova-tecla"):
        "leitura: espera a próxima tecla do acionador, sem prendê-lo, e a põe no rascunho; "
        "quem grava é o «Guardar»",
    ("08-conexoes.html", "acionador-botao"):
        "tela: escolhe no desenho o botão da tecla, no rascunho; quem grava é o «Guardar»",
    ("08-conexoes.html", "diagnostico"):
        "tela: abre a janela do Diagnóstico no controle do cartão; nada se grava",
    ("08-conexoes.html", "diagnostico-quem"):
        "tela: o controle examinado na janela do Diagnóstico; nada se grava",
    ("08-conexoes.html", "diagnostico-de-novo"):
        "tela: zera a procura da janela do Diagnóstico; nada se grava",
    ("08-conexoes.html", "diagnostico-firmware"):
        "tela: a linha do firmware passa a dizer onde a atualização se faz; nada se grava",
    ("08-conexoes.html", "diagnostico-motores"):
        "ato: o motor esquerdo e depois o direito, e a vibração volta ao jogo; nada se grava",
    ("08-conexoes.html", "testar-controle"):
        "tela: abre a janela do teste no controle do cartão e zera a medida; nada se grava",
    ("08-conexoes.html", "teste-quem"):
        "tela: o controle medido na janela do teste; nada se grava",
    ("08-conexoes.html", "teste-de-novo"):
        "tela: zera a medida da janela do teste; nada se grava",
    ("08-conexoes.html", "teste-motores"):
        "ato: o motor esquerdo e depois o direito, e a vibração volta ao jogo; nada se grava",
    ("09-sistema.html", "atualizar"):
        "ato: o serviço relê a configuração (`daemon.reload`) e confere",
    ("10-perfis.html", "ativar"):
        "ato: ativa o perfil escolhido (`profile.switch`); o perfil que vale é "
        "da sessão do daemon, e os campos do perfil já estão no disco",
    ("10-perfis.html", "procurar"):
        "memória da janela: o filtro que quem usa digitou; um filtro que voltasse "
        "do disco esconderia perfis na próxima abertura",
    ("10-perfis.html", "recarregar"):
        "leitura: relê a lista de perfis do disco agora",
    ("10-perfis.html", "selecionar"):
        "tela: abre o perfil no editor; mudar o perfil é o gesto do campo, que grava",
    ("mapa-das-portas.html", "reexaminar"):
        "leitura: relê a máquina e devolve o arranjo novo para a página",
}


GRAVAM_SEM_DECLARAR = protegido.com_a_secao(GRAVAM_SEM_DECLARAR, pacotes.GESTOS)
ATOS = protegido.com_a_secao(ATOS, pacotes.GESTOS)


def _declarados() -> set[Chave]:
    return set(pacotes.GESTOS_QUE_MEXEM)


def _categorias() -> dict[str, set[Chave]]:
    return {
        "grava=": _declarados(),
        "isento": set(protegido.ISENTOS),
        "GRAVAM_SEM_DECLARAR": set(GRAVAM_SEM_DECLARAR),
        "ATOS": set(ATOS),
    }


def test_todo_gesto_tem_um_veredito() -> None:
    """Gesto registrado sem veredito reprova, nomeado."""
    classificados = set().union(*_categorias().values())
    sem = sorted(f"{p}·{n}" for p, n in set(pacotes.GESTOS) - classificados)
    assert not sem, (
        "gesto(s) sem veredito — ele muda uma escolha de quem usa e não grava, ou não "
        "é escolha e ninguém disse por quê:\n  " + "\n  ".join(sem)
        + "\n\nSe o gesto muda uma escolha, ele grava no clique e declara "
          "`grava=`; se não é escolha, entra em `ATOS` com a razão.")


def test_toda_entrada_aponta_um_gesto_e_nao_cruza() -> None:
    """As duas tabelas daqui só nomeiam gesto que existe, e cada gesto está numa só."""
    registrados = set(pacotes.GESTOS)
    for nome, tabela in (("GRAVAM_SEM_DECLARAR", GRAVAM_SEM_DECLARAR), ("ATOS", ATOS)):
        fantasmas = sorted(f"{p}·{n}" for p, n in set(tabela) - registrados)
        assert not fantasmas, f"{nome} nomeia gesto que não existe: {fantasmas}"
        sem_razao = sorted(f"{p}·{n}" for (p, n), r in tabela.items()
                           if len(r.strip()) < 30)
        assert not sem_razao, f"{nome} sem razão escrita: {sem_razao}"

    categorias = _categorias()
    nomes = sorted(categorias)
    for i, a in enumerate(nomes):
        for b in nomes[i + 1:]:
            nos_dois = sorted(f"{p}·{n}" for p, n in categorias[a] & categorias[b])
            assert not nos_dois, f"gesto(s) em «{a}» e em «{b}» ao mesmo tempo: {nos_dois}"


ESCREVEM_PELO_DAEMON = frozenset({"sensor_set_detalhado"})


def test_o_ato_nao_grava(monkeypatch: pytest.MonkeyPatch) -> None:
    """A árvore de cada ato não alcança porta de escrita nenhuma."""
    monkeypatch.setattr(protegido, "ESCREVEM",
                        set(protegido.ESCREVEM) | ESCREVEM_PELO_DAEMON)
    gravam = sorted(f"{p}·{n} (por `{sorted(portas)[0]}`)"
                    for (p, n) in ATOS
                    if (portas := protegido._portas(pacotes.GESTOS[(p, n)])))
    assert not gravam, (
        "gesto(s) em `ATOS` que gravam — tire da lista e declare `grava=`:\n  "
        + "\n  ".join(gravam))


def test_o_sensor_grava_pelo_daemon() -> None:
    """As duas pontas do único que grava pelo daemon: o gesto chama, o daemon grava."""
    gesto = inspect.unwrap(pacotes.GESTOS[("01-jogar.html", "sensor")])
    fonte = pathlib.Path(gesto.__code__.co_filename).read_text(encoding="utf-8")
    corpo = next(no for no in ast.walk(ast.parse(fonte))
                 if isinstance(no, ast.FunctionDef) and no.name == gesto.__name__)
    chama = {no.func.attr for no in ast.walk(corpo)
             if isinstance(no, ast.Call) and isinstance(no.func, ast.Attribute)}
    assert "sensor_set_detalhado" in chama, (
        f"o gesto do sensor deixou de chamar `sensor.set`: {sorted(chama)}")

    from hefesto_dualsense4unix.daemon import ipc_handlers

    arvore = ast.parse(pathlib.Path(ipc_handlers.__file__).read_text(encoding="utf-8"))
    handler = next(no for no in ast.walk(arvore)
                   if isinstance(no, ast.AsyncFunctionDef)
                   and no.name == "_handle_sensor_set")
    grava = {getattr(no.func, "id", getattr(no.func, "attr", ""))
             for no in ast.walk(handler) if isinstance(no, ast.Call)}
    grava |= {no.id for no in ast.walk(handler) if isinstance(no, ast.Name)}
    assert grava & {"save_profile", "gravar_pelo_gesto"}, (
        "o `sensor.set` do daemon deixou de gravar: o sensor que quem usa "
        "desliga voltaria ligado no próximo Salvar ou na próxima troca")


def test_a_regua_nao_esta_vazia() -> None:
    """Guarda de vacuidade: o registro e as quatro categorias têm gente."""
    categorias = _categorias()
    assert len(pacotes.GESTOS) >= 100, len(pacotes.GESTOS)
    assert all(categorias.values()), {k: len(v) for k, v in categorias.items()}
