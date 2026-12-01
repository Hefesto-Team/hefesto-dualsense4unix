#!/usr/bin/env python3
"""A RÉGUA DE PRONTO de toda feature da tela — CABO-BT-PERFIL-CONTROLE-01."""
from __future__ import annotations

import ast
import csv
import functools
import pathlib
import re
import sys

RAIZ = pathlib.Path(__file__).resolve().parents[1]
SRC = RAIZ / "src"
PAGINAS = RAIZ / "src/hefesto_dualsense4unix/interface/paginas"
PACOTES = RAIZ / "src/hefesto_dualsense4unix/interface/pacotes"
MAPA = RAIZ / "docs/data/mapa-controles.csv"
ESQUEMA = RAIZ / "src/hefesto_dualsense4unix/profiles/schema.py"
MAQUINA = RAIZ / "src/hefesto_dualsense4unix/utils/maquina.py"

_SIM = {"sim", "1", "true"}

_DO_EXTERNO = ("declara o controle externo (a cor do plástico, a chave de modo, a ordem dos "
               "botões) no `maquina.json` (`ControleDeclarado`) — é da máquina, e nada muda no "
               "aparelho")

NAO_E_DO_APARELHO: dict[str, str] = {
    **{gesto: "a atualização do Hefesto e das peças da máquina (O-HEFESTO-SE-ATUALIZA-INTEIRO-01) "
              "— é do computador, nunca do controle"
       for gesto in ("atualizacoes-abrir", "atualizacoes-agora-nao", "atualizacoes-anteriores",
                     "atualizacoes-atualizar", "atualizacoes-fechar", "atualizacoes-lista",
                     "atualizacoes-parar", "atualizacoes-registro", "atualizacoes-tentar",
                     "atualizacoes-continuar", "atualizacoes-fechar-a-steam",
                     "atualizacoes-registro-copiar", "atualizacoes-registro-salvar",
                     "atualizacoes-registro-voltar", "atualizacoes-reiniciar-o-computador",
                     "atualizacoes-nao-reiniciar", "atualizacoes-confirmar-o-reinicio", "correcoes-do-sistema",
                     "atualizar-sozinho", "peca-da-atualizacao", "pecas-do-grupo",
                     "prazo-da-atualizacao", "voltar-a-anterior")},
    **{gesto: "os primeiros passos de quem acabou de instalar (as permissões, a versão do Hefesto "
              "e as entradas USB) — é do computador, nunca do controle"
       for gesto in ("bv-ir", "bv-voltar", "bv-seguir", "bv-depois", "bv-sem-faixa", "bv-canal",
                     "bv-calada", "bv-tentar", "bv-gravar-entrada", "bv-anotar-entrada",
                     "bv-medir",
                     "bv-fechar-entradas", "bv-medi-todas")},
    "calibrar-sinal": "O passo do sentido só lê o giro da peça e diz o veredito: não grava "
                      "estado nenhum, nem no aparelho, nem no perfil.",
    "escolher-na-fita": "escolhe qual controle a aba edita — não muda o aparelho",
    "padrao-da-aba": "devolve a aba ao desenho — é da tela",
    "vizinho-o-que-e": "abre a explicação de um vizinho de porta — é texto",
    "procurar": "filtra a lista dos perfis pelo que se digitou — é da tela",
    "adicionar-lancador": "registra onde um lançador está — é da máquina",
    "editar-o-css-da-modificacao": "abre o `meu.css` da extensão no editor — é texto da pessoa, "
                                   "e nada aqui toca o controle",
    "procurar-o-arquivo": "abre o seletor do sistema para apontar o "
                          "`.desktop` — é da máquina, e nada aqui toca o "
                          "controle",
    "copiar-registro": "copia o registro técnico para a área de transferência "
                       "— é leitura (o «Ver detalhes» saiu em 25/09/2026)",
    "criar-perfil-para-um-jogo": "abre a escolha do jogo para um perfil novo — "
                                 "é da tela",
    "mic-retorno": "liga e desliga o RETORNO do microfone — um `pw-loopback` "
                   "entre o nó de captura deste controle e a saída padrão. É "
                   "leitura do microfone mais uma tocada na saída, e não muda "
                   "estado nenhum: nem no aparelho, nem no perfil. **E NÃO "
                   "PERSISTE DE PROPÓSITO** — por padrão segue "
                   "desligado (21/09/2026), e um retorno que renascesse "
                   "ligado poria a voz de quem usa no ar sem ninguém ter clicado. O "
                   "volume e o ganho que ele reflete são dos deslizantes ao "
                   "lado, que têm as quatro respostas por conta deles "
                   "(TESTAR-O-MICROFONE-01, 20/09/2026)",
    "hefesto": "liga e desliga o MODO do produto — é do serviço",
    "parar-ou-retomar": "para, retoma ou ativa o serviço — é systemd (o "
                        "«Parar» e o «Retomar» viraram um botão só em 25/09/2026)",
    "reiniciar": "reinicia o serviço — é systemd",
    "atualizar": "atualiza o produto — é da máquina",
    "menu-atualizar": "o mesmo «atualizar» da aba Sistema, pelo menu do botão direito — é da máquina",
    "menu-desligar": "o mesmo «parar-ou-retomar» da aba Sistema, pelo menu do botão direito — é systemd",
    "menu-reiniciar": "o mesmo «reiniciar» da aba Sistema, pelo menu do botão direito — é systemd",
    "menu-reconectar": "o mesmo «reconectar» da aba Jogar, pelo menu do botão direito — é de todos os controles",
    "menu-fechar": "fecha a janela do Hefesto — é da tela",
    "autostart": "liga junto com o computador — é do sistema",
    "corrigir-modo": "conserta o modo de execução do serviço — é da máquina",
    "restaurar-de-fabrica": "devolve o perfil de fábrica — é do perfil",
    "perfil-da-mesa": "escolhe o perfil de energia — é do daemon",
    "correcoes-automaticas": "liga ou desliga as correções automáticas do computador a cada jogo "
                             "novo — é da máquina, e nada muda no aparelho",
    "salvar-registro": "grava o registro técnico num arquivo — é leitura do diário",
    "tamanho-da-interface": "escolhe o tamanho da interface — é da tela",
    "bandeja": "mostra ou esconde o ícone do Hefesto na bandeja da sessão — é do sistema",
    "janela-ao-entrar": "liga ou desliga a abertura da janela quando a sessão começa — é do "
                        "sistema",
    "examinar-portas": "examina as portas USB — é leitura do barramento",
    "escolher-aparelho": "escolhe o aparelho da aba Conexões — é da tela",
    "escolher-entrada": "escolhe a entrada — é da tela",
    "nova-entrada": "declara uma entrada nova — é da máquina",
    "nova-extensao": "declara uma extensão nova — é da máquina",
    "nova-face": "declara uma face do gabinete — é da máquina",
    "sala-altura": "a altura do gabinete no desenho — é da máquina",
    "sala-visada": "a visada do desenho — é da tela",
    "tirar-daqui": "tira uma declaração da máquina",
    "ignorar": "ignora um aparelho — é da máquina",
    "alvo": "escolhe o alvo do exame — é da tela",
    "dono-renomear": "dá nome a quem joga com o controle, na memória dos controles "
                     "— é da máquina",
    "apoio-de": "declara no `maquina.json` qual controle este apoia (`controles[chave].apoia`) "
                "— é da máquina; a soma da entrada é do daemon e vale no cabo e no rádio",
    "mapear-comecar": "o Mapear Entradas começa a olhar as portas — é da máquina",
    "mapear-gravar": "grava o nome e o lugar da porta da vez no mapa das portas do "
                     "`maquina.json` — é da máquina",
    "mapear-parar": "o Mapear Entradas para de olhar as portas — é da máquina",
    "modo-dualsense": "o modo é UM para todos — decisão de 08/09 "
                      "(`D-0809-O-MODO-E-UM-PARA-TODOS-OS-CONTROLES`)",
    "modo-navegacao": "idem",
    "modo-steam": "idem",
    "modo-xbox": "idem",
    "modo-nintendo": "idem: o Nintendo Pro é o modo único sem caminho, igual para todos "
                     "(`D-2710-O-MODO-E-UM-SO-PARA-TODOS-OS-CONTROLES`)",
    "modo-nativo": "idem: o Nativo tira o Hefesto do meio para todos, e a Steam do jogo da vez",
    "configurar-lancador": "abre a janela do lançador — é da tela",
    "diagnostico": "abre a janela do diagnóstico daquele controle — é da tela",
    "diagnostico-quem": "escolhe o controle examinado na janela do diagnóstico — é da tela",
    "diagnostico-de-novo": "zera a procura da janela do diagnóstico — é da tela",
    "diagnostico-firmware": "mostra na linha do firmware onde a atualização se faz — é da tela",
    "diagnostico-corrigir": "grava `analogicos.zona_morta` na peça do controle examinado — é do "
                            "perfil e por controle; o ATO no aparelho é o do motor, o mesmo no "
                            "cabo e no rádio",
    "diagnostico-copiar": "põe o resultado do diagnóstico na área de transferência, sem "
                          "endereço — é da máquina",
    "identificar-lancador": "procura o lançador de novo no disco — é leitura da máquina",
    "criar-perfil-do-jogo": "cria o perfil do jogo escolhido na janela dos lançadores — é do perfil",
    "ligar-modificacao": "liga ou desliga uma extensão — é do supervisor da máquina",
    "configurar-modificacao": "abre a janela de uma extensão — é da tela",
    "abrir-a-configuracao-do-lancador": "roda o comando de configuração que a extensão de lançador "
                                        "declara, solto da interface — é da máquina",
    "ver-o-sim-da-modificacao": "abre a folha com o aviso e as permissões da extensão antes de "
                                "ligar — é da tela",
    "controle-vivo-da-modificacao": "o chip troca o controle que o desenho da janela mostra — é da tela",
    "guardar-opcao-da-modificacao": "guarda uma opção da extensão no `opcoes.json` da extensão — é da máquina",
    "opcao-por-jogo": "o «Para» da janela da extensão escolhe o jogo cujo valor a janela mostra — é da tela",
    "opcao-ao-padrao": "o ↺ tira o valor próprio do jogo no `por-jogo.json` da extensão — é da "
                       "máquina e do jogo, não de um controle",
    "mais-da-modificacao": "o ⋮ da extensão (atualizar, ver as permissões, remover) — é da máquina",
    "parar-tudo-da-modificacao": "o «Parar tudo» da janela pede à extensão que zere os aparelhos "
                                 "da extensão — é do serviço, não de um controle",
    "chave-da-modificacao": "a chave Ligado/Desligado da janela grava a opção da extensão no "
                            "`opcoes.json` da extensão e, desligada, pede que zere os aparelhos — é da "
                            "máquina e do serviço, não de um controle",
    "memoria-do-jogo-da-modificacao": "a chave Memória do jogo em cena grava a escolha do jogo no "
                                      "`memoria_dos_jogos.json` da casa — é do jogo e da máquina, "
                                      "não de um controle",
    "escolher-o-lancador": "abre o seletor do sistema para apontar o atalho do lançador — é da máquina",
    "guardar-lancador": "guarda o atalho e o perfil por jogo do lançador — é da máquina",
    "instalar-modificacao": "instala uma extensão de um endereço git ou de uma pasta — é da máquina",
    "instalar-da-vitrine": "instala uma extensão do catálogo assinado, do endereço da entrada — é da máquina",
    "escolher-arquivo-da-modificacao": "abre o seletor do sistema para apontar o "
                                       "`hefesto-mod.json` — é da máquina",
    "ver-impedimentos": "abre a lista do que a Steam impede no jogo — é leitura da máquina",
    "resolver-impedimento": "cura um impedimento do jogo na Steam — é do disco da máquina",
    "layout-da-steam-no-perfil": "leva a troca de botões e a mira lidas do layout da Steam ao "
                                 "perfil do jogo — é do perfil do jogo, não de um controle",
    "resolver-todos-os-impedimentos": "cura todos os impedimentos do jogo — é do disco da máquina",
    "cadeado": "trava o perfil ativo — é do perfil",
    "reconectar": "reconcilia os jogadores — é da mesa, não de um controle",
    "novo-hub": "abre a pergunta curta do hub na 08 — estado de tela, é da máquina",
    "novo-hub-cancelar": "idem",
    "novo-hub-gravar": "declara o hub na máquina (`machine_declare`) — é da máquina, não de um controle",
    "teclado": "escolhe a Função do teclado (Sempre, Só fora do jogo, Só dentro do jogo, "
               "Desativado) — é do perfil e do serviço, e o ATO no aparelho é o de cada linha",
    "linha-de-botao": "grava o que uma linha de botão faz no perfil ou no computador — o ATO "
                      "no aparelho é o de cada linha, que já responde as quatro",
    "permitir-navegacao": "escolhe a navegação (Interna, Steam ou Uso geral) — é do serviço "
                          "(o Big Picture do `modo-steam` e o tipo da Interna), nunca do perfil",
    "travar-navegacao": "trava ou destrava a navegação dos controles na janela (a `ligada` do "
                        "`navegacao_interna.flag`) — é do serviço, nunca do perfil",
    "na-steam": "escolhe o que a Steam navega (o Big Picture) — é do serviço, nunca do perfil",
    "point-and-click-perfil": "escolhe o perfil que o point and click usa — é da máquina "
                              "(`mouse.point_and_click` do `maquina.json`)",
    "mapa-perfil": "escolhe qual perfil o mapa do controle edita — é da tela",
    "mapa-nome": "o nome do perfil em edição no mapa — é do perfil, vale no Guardar",
    "mapa-usar-em": "o jogo a que o perfil em edição se liga — é do perfil, vale no Guardar",
    "mapa-botao": "escolhe a linha de botão que o mapa vai mudar — é da tela",
    "mapa-escolher": "escolhe no que o botão vira — é do perfil, vale no Guardar",
    "mapa-gravar-tecla": "grava a tecla, o botão do mouse ou o botão do controle apertado — é do perfil, vale no Guardar",
    "mapa-mover-com": "escolhe o analógico que move o cursor — é do perfil, vale no Guardar",
    "mapa-padrao": "devolve o mapa ao padrão — é da tela, vale no Guardar",
    "mapa-cancelar": "larga o que o mapa não guardou — é da tela",
    "mapa-guardar": "grava o perfil em edição no mapa — é do perfil",
    "mapa-sequencia-gravar": "grava a sequência do botão no controle (o laço do serviço carimba "
                             "o tempo) — vale no Guardar, por controle, nos dois transportes",
    "mapa-sequencia-jeito": "escolhe como a sequência corre (uma vez, repete, alterna) — é do "
                            "perfil, vale no Guardar",
    "mapa-sequencia-ritmo": "escolhe o ritmo da sequência (rápido, normal, devagar) — é do "
                            "perfil, vale no Guardar",
    "mapa-sequencia-tocar": "toca a sequência uma vez no pad virtual, sem guardar nada — é do "
                            "serviço, igual no cabo e no rádio",
    "acao-do-gesto": "escolhe a ação de um gesto — é do perfil",
    "novo-gesto": "acrescenta um gesto do PS — é da máquina (`maquina.json`), nunca do perfil",
    "remover-gesto": "tira um gesto do PS — é da máquina (`maquina.json`), nunca do perfil",
    "ac-liga": "liga ou desliga um chip da janela Acessibilidade — é do rascunho da tela, vale no Guardar",
    "ac-passo": "um passo de número da janela Acessibilidade — é do rascunho da tela, vale no Guardar",
    "ac-escolhe": "escolhe a mão, a curva ou o giroscópio na janela Acessibilidade — é do rascunho da tela, "
                  "vale no Guardar",
    "ac-escopo": "diz se o Guardar da Acessibilidade escreve no perfil ou no controle do «Para» — é da tela",
    "ac-padrao": "enche o rascunho da Acessibilidade com o de fábrica — é da tela, vale no Guardar",
    "ac-cancela": "larga o rascunho da Acessibilidade — é da tela",
    "ac-guarda": "grava `ativacao` e `analogicos` no perfil ou na peça do «Para», e o giro pelo `mira.set` "  # (noqa-acento)
                 "do controle — é do perfil e por controle; o ATO no aparelho é o do motor, o mesmo "
                 "no cabo e no rádio",
    "vel-cursor": "a velocidade do cursor — é da emulação de mouse, global para todos os controles",
    "vel-rolagem": "idem",
    "modo-dos-gatilhos": "o par Automático | Personalizado dos gatilhos grava `triggers.modo` "
                         "no perfil — o ATO no aparelho é o do gesto `modo` da 03",
    "modo-da-vibracao": "o par Automático | Personalizado da vibração grava `rumble.modo` no "
                        "perfil — o ATO no aparelho é o de cada ajuste da 05",
    "modo-dos-controles": "o par Automático | Personalizado dos controles grava "
                          "`controles_modo` no perfil — o ATO no aparelho é o de cada ajuste da 02",
    "criar-efeito": "guarda no `gui_prefs` um efeito criado, com a chave da feature — é "
                    "da tela; o ATO no aparelho é o do gesto que aplica o efeito",
    "abrir-adaptador": "abre um adaptador no acordeão — é da tela",
    "adaptador-reordenar": "grava a ordem em que se arrastaram as caixas dos adaptadores, "
                           "no `gui_prefs` — é da tela",
    "sugerir-alocacao": "mostra a sugestão da central para um adaptador — é da tela",
    "aceitar-sugestao": "abre a pergunta de mover a partir do balão — é da tela; "
                        "quem move é o `confirmar-mudanca`",
    "cancelar-mudanca": "fecha a pergunta de mover — é da tela",
    "escolher-adaptador": "escolhe o adaptador do próximo «Conectar» — é da tela",
    "equilibrar-radio": "abre a proposta da central de rádio — é da tela",
    "confirmar-mudanca": "move um aparelho de adaptador (`radio.mover`) — é o rádio "
                         "da máquina: o controle continua o mesmo, com o mesmo perfil",
    "conectar-aparelho": "abre o painel do «Conectar» (sem alvo, só acorda o rádio parado); "
                         "com alvo, conecta um aparelho conhecido — é o rádio da máquina",
    "parear-aparelho": "pareia um aparelho achado num adaptador — é o rádio da máquina",
    "parear-o-pedido": "leva o controle conhecido que pede para parear ao adaptador que o ouve "
                       "(`radio.mover`) — é o rádio da máquina, para P1–P4",
    "tentar-de-novo": "liga a busca no mesmo adaptador da linha que não chegou "
                      "(`radio.busca.set`), ou refaz o mover do aparelho que não é "
                      "controle — é o rádio da máquina",
    "parear-de-novo": "esquece o par velho do controle que não conectou "
                      "(`esquecer_o_pareamento`) e liga a busca no mesmo adaptador — é o "
                      "rádio da máquina",
    "esquecer-aparelho": "o «Esquecer» do «⋮» abre a pergunta de esquecer — é da "
                         "tela",
    "confirmar-esquecer": "esquece o pareamento deste aparelho NESTE adaptador "
                          "(`esquecer_o_pareamento`) — é o rádio da máquina: os "
                          "outros adaptadores não se tocam",
    "radio-procurar": "liga e desliga a busca do rádio (`radio.busca.set`) — é o "
                      "rádio da máquina: o controle que já está no ar não muda",
    "aparelho-menu": "abre o «⋮» de um pareado — é da tela; quem esquece é o "
                     "`confirmar-esquecer`",
    "dispensar-linha": "tira a linha «Não Conectou» (`radio.dispensar`), lembrada "
                       "pela central — é do rádio da máquina, sem perfil nem controle",
    "ligar-mesmo-assim": "sobe a ponte de som além do limite do adaptador "
                         "(`radio.ponte.ligar_aqui`) — é do rádio da máquina, e o "
                         "som em si responde pelas linhas do `rota` e do `volume`",
    "adaptador-renomear": "dá nome ao LUGAR do adaptador no `maquina.json` — é da máquina",
    "aparelho-renomear": "dá nome a um aparelho no BlueZ (`Alias`) — é da máquina",
    "entrada-comecar": "começa o «Mapear Entrada a Entrada» — é da máquina "
                       "(as entradas do gabinete)",
    "entrada-face": "grava a face de uma entrada no `maquina.json` — é da máquina",
    "entrada-pular": "pula uma entrada da cerimônia — é da tela",
    "entrada-levantar": "passa a cerimônia para a fase em pé — é da tela",
    "entrada-nao-alcanco": "tira uma entrada da conta no `maquina.json` — é da máquina",
    "entrada-parar": "fecha a cerimônia — é da tela",
    "receptor-descobrir": "descobre a faixa do receptor 2.4G por eliminação e a grava no "
                          "`maquina.json` — é da máquina",
    "externo-cor": _DO_EXTERNO,
    "externo-modo": _DO_EXTERNO,
    "externo-botoes": _DO_EXTERNO,
    "selecionar": "abre um perfil no editor — é da tela",
    "ativar": "troca o perfil ativo (`profile.switch`) — é do perfil; o ATO no aparelho é o "
              "de cada feature do perfil, que responde as quatro por conta própria",
    "aplicar": "manda o perfil ativo inteiro aos controles, sem gravar — é do perfil; o ATO "
               "no aparelho é o de cada feature do perfil",
    "salvar": "regrava o perfil ativo — é do perfil",
    "salvar-e-aplicar": "regrava o perfil ativo e o manda aos controles (o Start da Interna) — é "
                        "do perfil; o ATO no aparelho é o de cada feature do perfil",
    "exportar": "escreve o perfil ativo num `.json` da pasta pessoal — é do disco",
    "importar": "carrega um perfil de um `.json` escolhido — é do perfil",
    "voltar-a-de-ontem": "desfaz a última gravação do perfil aberto — é do perfil",
    "perfis.renomear": "renomeia o perfil — é do perfil",
    "editor.estilo": "aplica a receita de um Estilo de Jogo no perfil — é do perfil; o ATO "
                     "no aparelho é o de cada feature da receita",
    "editor.jogo": "o jogo que faz o perfil entrar — é do perfil",
    "editor.ordem": "a ordem entre os perfis do mesmo jogo — é do perfil",
    "editor.alvo": "onde o perfil se aplica, nos controles ou num evento — é do perfil",
    "editor.quando": "o evento e o comando gravados no perfil — é do perfil; quem roda o "
                     "comando é a sprint do motor dos eventos",
    "novo": "cria um perfil em branco — é do perfil",
    "duplicar": "copia um perfil — é do perfil",
    "remover": "apaga um perfil do disco — é do perfil",
    "recarregar": "relê a lista de perfis do disco — é leitura",
    "ordenar": "ordena a tabela dos perfis — é da tela",
    "largura-da-coluna": "grava a largura de uma coluna da tabela dos perfis — é da tela",
    "entrada-o-que-tem": "declara «Direto» ou «Hub» numa entrada do `maquina.json` — é da "
                         "máquina",
    "entrada-extensor": "declara o cabo de extensão de uma entrada — é da máquina",
    "entrada-lugar": "declara a face do gabinete de uma entrada — é da máquina",
    "entrada-velocidade": "declara USB 3.0 ou 2.0 numa entrada — é da máquina",
    "entrada-nome": "dá nome a uma entrada — é da máquina",
    "entrada-trocar": "troca duas entradas de posição no mapa das portas — é da máquina",
    "entrada-ensinar": "ensina em qual entrada um aparelho está — é da máquina",
    "aparelho-tipo": "o tipo que o usuário dá a um aparelho USB pelo `vid:pid` — é da máquina",
    "aparelho-nome": "o nome que o usuário dá a um aparelho USB pelo `vid:pid` — é da máquina",
    "voltar-ao-automatico": "tira o que o usuário declarou do aparelho e da entrada — é da "
                            "máquina",
    "reexaminar": "relê as portas da máquina — é leitura do barramento",
    "usar-como-botoes": "abre a janela do acionador na linha do aparelho de entrada — é da tela",
    "acionador-nova-tecla": "espera a próxima tecla do acionador, sem prendê-lo — é leitura "
                            "do aparelho da máquina",
    "acionador-botao": "escolhe, no desenho, o botão do controle onde a tecla cai — é da tela "
                       "até o «Guardar»",
    "acionador-guardar": "declara o controle e as teclas do acionador no `maquina.json` — é "
                         "da máquina",
    "testar-controle": "abre a janela do teste no controle do cartão e zera a medida — é da tela",
    "teste-quem": "escolhe o controle medido na janela do teste — é da tela",
    "teste-de-novo": "zera a medida da janela do teste — é da tela",
    "teste-zona-morta": "grava `analogicos.zona_morta` na peça do controle medido — é do perfil e "
                        "por controle; o ATO no aparelho é o do motor, o mesmo no cabo e no rádio",
    "teste-copiar": "põe a ficha do teste na área de transferência, sem endereço — é da máquina",
    "acao-da-modificacao": "um botão que a extensão declarou (Procurar, Testar, a chave de um "
                           "aparelho) — é do serviço da extensão, não de um controle",
    "mover-o-livre-da-modificacao": "o controle livre da extensão, no compasso de 1/20 s — é do "
                                    "serviço da extensão, não de um controle",
    "arrastar-a-opcao-da-modificacao": "o arrastar de um deslizante da extensão, no compasso de "
                                       "1/20 s — é do serviço da extensão, não de um controle",
    "arrastar-a-barra-do-aparelho": "o arrastar da barra de um aparelho da extensão, no compasso "
                                    "de 1/20 s — é do serviço da extensão, não de um controle",
    "soltar-a-barra-do-aparelho": "o soltar da barra de um aparelho vai à extensão, que grava — "
                                  "é do serviço da extensão, não de um controle",
    "soltar-o-livre-da-modificacao": "o soltar do controle livre zera o que a extensão toca — é "
                                     "do serviço da extensão",
    "mensagem-da-pagina-da-modificacao": "a mensagem da página própria vai só àquela extensão "
                                         "e a resposta volta à página — é do serviço da "
                                         "extensão, não de um controle",
    "gravar-o-livre-da-modificacao": "grava o arrastar numa forma do rascunho da janela — é da "
                                     "tela até o «Guardar»",
    "esquecer-a-forma-do-livre": "tira uma forma gravada do rascunho da janela — é da tela até "
                                 "o «Guardar»",
    "cancelar-modificacao": "o Cancelar e o X da janela da extensão (com rascunho, o primeiro "
                            "arma o «Descartar») jogam fora o rascunho e devolvem à extensão o "
                            "modo guardado do controle livre — é da tela e do serviço da "
                            "extensão, não de um controle",
    "aba-da-modificacao": "a aba trocada na janela da extensão fica a aberta ao redesenhar e "
                          "desarma o «Esquecer» — é da tela, não de um controle",
    "modo-do-livre-da-modificacao": "Soltar, Segurar ou Repetir do controle livre, no rascunho "
                                    "da janela até o «Guardar» — é da tela e do serviço da "
                                    "extensão, não de um controle",
    "importar-na-modificacao": "copia um arquivo da pessoa (tema, logo, CSS) para a pasta de "
                               "dados da extensão, pela régua do formato — é da máquina",
    "tirar-da-modificacao": "apaga a cópia importada e esvazia a opção — é da máquina",
    "exportar-o-tema-da-modificacao": "salva as cores do tema em uso num arquivo que a pessoa "
                                      "escolhe — é da máquina, não de um controle",
}

DO_APARELHO: dict[str, tuple[str, ...]] = {
    "volume": ("audio.microfone.volume", "audio.alto_falante.volume"),
    "rota": ("audio.alto_falante.rota",),
    "volume-padrao": ("audio.alto_falante.volume",),
    "sensor": ("movimento.giroscopio",),
    "cor": ("luz.lightbar.cor",),
    "brilho": ("luz.lightbar.cor",),
    "efeito-da-luz": ("luz.lightbar.cor",),
    "player": ("luz.led_jogador.escrita_hefesto",),
    "brilho-luzes": ("luz.led_jogador.brilho",),
    "modo-da-luz": ("luz.lightbar.cor", "luz.led_jogador.escrita_hefesto"),
    "lado": ("vibracao.rumble.esquerdo", "vibracao.rumble.direito"),
    "custo-mic": ("audio.microfone.mudo",),
    "analogico-lado": ("movimento.giroscopio",),
    "touchpad": ("toque.touchpad.cursor", "toque.touchpad.dedos"),
    "haptica": ("vibracao.haptics_vcm",),
    "efeito-haptico": ("vibracao.haptics_vcm",),
    "efeito-imersao": ("vibracao.rumble.esquerdo", "vibracao.rumble.direito"),
    "testar-haptica": ("vibracao.haptics_vcm",),
    "imersao": ("gatilho.esquerdo.adaptativo", "gatilho.direito.adaptativo"),
    "sentir": ("gatilho.esquerdo.adaptativo", "gatilho.direito.adaptativo"),
    "intensidade": ("vibracao.rumble.esquerdo", "vibracao.rumble.direito"),
    "motor": ("vibracao.rumble.esquerdo", "vibracao.rumble.direito"),
    "testar": ("vibracao.rumble.esquerdo", "vibracao.rumble.direito"),
    "teste-motores": ("vibracao.rumble.esquerdo", "vibracao.rumble.direito"),
    "diagnostico-motores": ("vibracao.rumble.esquerdo", "vibracao.rumble.direito"),
    "parar": ("vibracao.rumble.esquerdo", "vibracao.rumble.direito"),
    "mira-sensibilidade": ("movimento.giroscopio",),
    "mira-tremor": ("movimento.giroscopio",),
    "mira-segurar": ("movimento.giroscopio",),
    "mira-inverter": ("movimento.giroscopio",),
    "calibrar-comecar": ("movimento.giroscopio",),
    "calibrar-rampa": ("movimento.giroscopio",),
    "mira-sensibilidade-h": ("movimento.giroscopio",),
    "mira-sensibilidade-v": ("movimento.giroscopio",),
    "mira-inicio": ("movimento.giroscopio",),
    "mira-velocidade": ("movimento.giroscopio",),
    "intensidade-do-gatilho": ("gatilho.esquerdo.adaptativo", "gatilho.direito.adaptativo"),
}

A_DIVIDA_CONHECIDA: dict[str, tuple[str, str]] = {
}

NO_PERFIL: dict[str, tuple[str | None, str | None]] = {
    "volume": ("mic", "mic"),
    "rota": ("speaker", "speaker"),
    "volume-padrao": ("speaker", "speaker"),
    "sensor": (None, "sensores"),
    "touchpad": (None, "sensores"),
    "cor": ("leds", "leds"),
    "brilho": ("leds", "leds"),
    "efeito-da-luz": ("leds", "leds"),
    "player": ("leds", "leds"),
    "brilho-luzes": ("leds", "leds"),
    "modo-da-luz": ("leds", "leds"),
    "lado": ("rumble", "rumble"),
    "analogico-lado": ("movimento", "movimento"),
    "haptica": (None, "rumble"),
    "efeito-haptico": (None, "rumble"),
    "efeito-imersao": (None, "rumble"),
    "testar-haptica": (None, "rumble"),
    "imersao": ("triggers", "triggers"),
    "sentir": (None, "triggers"),
    "intensidade": ("rumble", "rumble"),
    "motor": ("rumble", "rumble"),
    "testar": (None, "rumble"),
    "teste-motores": (None, "rumble"),
    "diagnostico-motores": (None, "rumble"),
    "parar": (None, "rumble"),
    "mira-sensibilidade": ("movimento", "movimento"),
    "mira-tremor": ("movimento", "movimento"),
    "mira-segurar": ("movimento", "movimento"),
    "mira-inverter": ("movimento", "movimento"),
    "calibrar-rampa": ("movimento", "movimento"),
    "mira-sensibilidade-h": ("movimento", "movimento"),
    "mira-sensibilidade-v": ("movimento", "movimento"),
    "mira-inicio": ("movimento", "movimento"),
    "mira-velocidade": ("movimento", "movimento"),
    "intensidade-do-gatilho": (None, "triggers"),
}


NO_CONTROLE: dict[str, str] = {
    "custo-mic": "microfone_mudo",
}

NO_ARQUIVO_DO_CONTROLE: dict[str, tuple[str, str]] = {
    "calibrar-comecar": ("src/hefesto_dualsense4unix/utils/session.py", "gravar_os_zeros"),
}

_NO_CONTROLE = "no controle"
_SO_POR_CONTROLE = "só por controle"


def _grava_no_fonte(fonte: pathlib.Path, funcao: str) -> bool:
    """A função que grava existe no fonte (lida, não importada)."""
    try:
        texto = fonte.read_text(encoding="utf-8")
    except OSError:
        return False
    return re.search(rf"^def {re.escape(funcao)}\(", texto, re.M) is not None


def _aba(pagina: str) -> str:
    """`01-jogar.html` → `01`; `calibrar-sensores.html` → `calibrar-sensores`; `*` → `*`."""
    nome = pagina.removesuffix(".html")
    return nome[:2] if re.match(r"^\d\d-", nome) else nome


def gestos_das_paginas(pasta: pathlib.Path = PAGINAS) -> dict[str, list[str]]:
    """`{gesto: [abas]}` das dez páginas publicadas, SEM os blocos `<style>`.

    Um `data-gesto` dentro do CSS (`select.pronto[data-gesto="externo-cor"]`) é um seletor
    de estilo, não um botão: lido com o estilo, ele entrava na régua por acidente.
    """
    fora: dict[str, list[str]] = {}
    for pagina in sorted(pasta.glob("*.html")):
        if not re.match(r"^\d\d-", pagina.name):
            continue
        texto = _SEM_ESTILO.sub("", pagina.read_text(encoding="utf-8"))
        for gesto in sorted(set(re.findall(r'data-gesto="([a-z0-9_@:.-]+)"', texto))):
            fora.setdefault(gesto, []).append(_aba(pagina.name))
    return fora


_SEM_ESTILO = re.compile(r"<style\b[^>]*>.*?</style\s*>", re.S | re.I)


def _modulo_do_arquivo(arquivo: pathlib.Path, src: pathlib.Path) -> str:
    partes = arquivo.relative_to(src).with_suffix("").parts
    return ".".join(partes[:-1] if partes[-1] == "__init__" else partes)


def _arquivo_do_modulo(modulo: str, src: pathlib.Path) -> pathlib.Path | None:
    base = src.joinpath(*modulo.split("."))
    for candidato in (base.with_suffix(".py"), base / "__init__.py"):
        if candidato.is_file():
            return candidato
    return None


@functools.cache
def _arvore(arquivo: pathlib.Path) -> ast.Module:
    return ast.parse(arquivo.read_text(encoding="utf-8"), filename=str(arquivo))


@functools.cache
def _constantes(arquivo: pathlib.Path) -> dict[str, str | None]:
    """As constantes de texto do módulo: `NOME = "..."`. Atribuída duas vezes com valores
    diferentes, a constante vale `None` (ambígua): a régua não escolhe entre as duas."""
    fora: dict[str, str | None] = {}
    for no in _arvore(arquivo).body:
        alvos: list[ast.expr] = []
        valor: ast.expr | None = None
        if isinstance(no, ast.Assign):
            alvos, valor = no.targets, no.value
        elif isinstance(no, ast.AnnAssign):
            alvos, valor = [no.target], no.value
        if not (isinstance(valor, ast.Constant) and isinstance(valor.value, str)):
            continue
        for alvo in alvos:
            if isinstance(alvo, ast.Name):
                antes = fora.get(alvo.id, valor.value)
                fora[alvo.id] = valor.value if antes == valor.value else None
    return fora


@functools.cache
def _importados(arquivo: pathlib.Path, src: pathlib.Path) -> dict[str, tuple[str, str | None]]:
    """`{apelido: (módulo, nome)}`: `nome` é `None` quando o apelido é o próprio módulo."""
    pacote = _modulo_do_arquivo(arquivo, src)
    if arquivo.name != "__init__.py":
        pacote = pacote.rpartition(".")[0]
    fora: dict[str, tuple[str, str | None]] = {}
    for no in ast.walk(_arvore(arquivo)):
        if isinstance(no, ast.Import):
            for a in no.names:
                if a.asname:
                    fora[a.asname] = (a.name, None)
        elif isinstance(no, ast.ImportFrom):
            if no.level:
                raiz = pacote.split(".")
                raiz = raiz[: len(raiz) - (no.level - 1)]
                modulo = ".".join([*raiz, *([no.module] if no.module else [])])
            else:
                modulo = no.module or ""
            for a in no.names:
                inteiro = f"{modulo}.{a.name}"
                if _arquivo_do_modulo(inteiro, src) is not None:
                    fora[a.asname or a.name] = (inteiro, None)
                else:
                    fora[a.asname or a.name] = (modulo, a.name)
    return fora


def _no_modulo(modulo: str, nome: str, src: pathlib.Path, fundo: int) -> str | None:
    arquivo = _arquivo_do_modulo(modulo, src)
    if arquivo is None or fundo > 4:
        return None
    if nome in _constantes(arquivo):
        return _constantes(arquivo)[nome]
    de_onde = _importados(arquivo, src).get(nome)
    if de_onde is None or de_onde[1] is None:
        return None
    return _no_modulo(de_onde[0], de_onde[1], src, fundo + 1)


def _texto(expr: ast.expr, arquivo: pathlib.Path, src: pathlib.Path) -> str | None:
    """O texto de um argumento de `@gesto(...)`: literal, constante do módulo, constante
    importada (`from x import NOME`) ou atributo de módulo importado (`desenho.ADICIONAR`)."""
    if isinstance(expr, ast.Constant) and isinstance(expr.value, str):
        return expr.value
    if isinstance(expr, ast.Name):
        if expr.id in _constantes(arquivo):
            return _constantes(arquivo)[expr.id]
        de_onde = _importados(arquivo, src).get(expr.id)
        if de_onde is not None and de_onde[1] is not None:
            return _no_modulo(de_onde[0], de_onde[1], src, 1)
        return None
    if isinstance(expr, ast.Attribute) and isinstance(expr.value, ast.Name):
        de_onde = _importados(arquivo, src).get(expr.value.id)
        if de_onde is not None and de_onde[1] is None:
            return _no_modulo(de_onde[0], expr.attr, src, 1)
    return None


@functools.cache
def _tuplas(arquivo: pathlib.Path) -> dict[str, list[ast.expr]]:
    """As tuplas do módulo: `NOME = (..., ...)`, com os elementos ainda por resolver."""
    fora: dict[str, list[ast.expr]] = {}
    for no in _arvore(arquivo).body:
        if isinstance(no, ast.Assign):
            alvos, valor = no.targets, no.value
        elif isinstance(no, ast.AnnAssign) and no.value is not None:
            alvos, valor = [no.target], no.value
        else:
            continue
        if isinstance(valor, ast.Tuple):
            fora.update({a.id: list(valor.elts) for a in alvos if isinstance(a, ast.Name)})
    return fora


def _paginas(expr: ast.expr, arquivo: pathlib.Path, src: pathlib.Path,
             fundo: int = 0) -> list[str] | None:
    """As páginas do primeiro argumento: um texto, ou uma tupla de textos do módulo ou importada."""
    um = _texto(expr, arquivo, src)
    if um is not None:
        return [um]
    elementos: list[ast.expr] | None = None
    if isinstance(expr, ast.Tuple):
        elementos = list(expr.elts)
    elif isinstance(expr, ast.Name) and expr.id in _tuplas(arquivo):
        elementos = _tuplas(arquivo)[expr.id]
    elif isinstance(expr, ast.Name) and fundo < 4:
        de_onde = _importados(arquivo, src).get(expr.id)
        outro = _arquivo_do_modulo(de_onde[0], src) if de_onde and de_onde[1] else None
        if de_onde and de_onde[1] and outro is not None:
            return _paginas(ast.Name(id=de_onde[1]), outro, src, fundo + 1)
    if not elementos:
        return None
    textos = [_texto(e, arquivo, src) for e in elementos]
    return None if None in textos else [t for t in textos if t is not None]


def _e_o_decorador(func: ast.expr) -> bool:
    if isinstance(func, ast.Name):
        return func.id == "gesto"
    return (isinstance(func, ast.Attribute) and func.attr == "gesto"
            and isinstance(func.value, ast.Name) and func.value.id == "pacotes")


def registro_do_fonte(
    pasta: pathlib.Path = PACOTES, src: pathlib.Path = SRC
) -> tuple[set[tuple[str, str]], list[str]]:
    """Os pares `(página, gesto)` de todo `gesto(...)` dos pacotes, LIDOS do fonte por `ast`.

    É o mesmo registro que `interface.pacotes.GESTOS` monta ao importar, sem importar: os
    pacotes carregam o GTK, e o job do CI que roda esta régua só tem o `pytest`. A régua
    da régua (`test_os_gestos_lidos_do_fonte_sao_os_do_registro.py`) confere os dois.
    Devolve também os que não se resolvem (`arquivo:linha`): argumento montado em tempo
    de execução é um gesto que esta leitura não vê, e a régua reprova em vez de calar.
    """
    pares: set[tuple[str, str]] = set()
    sem_texto: list[str] = []
    for arquivo in sorted(pasta.glob("*.py")):
        for no in ast.walk(_arvore(arquivo)):
            if not (isinstance(no, ast.Call) and _e_o_decorador(no.func)):
                continue
            paginas = _paginas(no.args[0], arquivo, src) if len(no.args) == 2 else None
            nome = _texto(no.args[1], arquivo, src) if len(no.args) == 2 else None
            if paginas and nome is not None:
                pares.update((pagina, nome) for pagina in paginas)
            else:
                onde = arquivo.relative_to(RAIZ) if arquivo.is_relative_to(RAIZ) else arquivo
                sem_texto.append(f"{onde}:{no.lineno} {ast.unparse(no)}")
    return pares, sem_texto


def gestos_da_tela() -> dict[str, list[str]]:
    """`{gesto: [abas]}`: a união das páginas publicadas (sem o estilo) com o registro dos
    pacotes (`@gesto`, lido do fonte). Nunca digitado."""
    fora = gestos_das_paginas()
    pares, _sem_texto = registro_do_fonte()
    for pagina, gesto in sorted(pares):
        abas = fora.setdefault(gesto, [])
        if _aba(pagina) not in abas:
            abas.append(_aba(pagina))
    return {g: sorted(abas) for g, abas in fora.items()}


def _linhas_do_mapa() -> dict[str, list[dict[str, str]]]:
    with MAPA.open(newline="", encoding="utf-8") as f:
        linhas = list(csv.DictReader(f))
    fora: dict[str, list[dict[str, str]]] = {}
    for linha in linhas:
        fora.setdefault(linha.get("chave", ""), []).append(linha)
    return fora


def _campos_do_esquema(classe: str, fonte: pathlib.Path = ESQUEMA) -> set[str]:
    """Os campos declarados numa classe do `schema.py` (ou de `fonte`), lidos do fonte."""
    texto = fonte.read_text(encoding="utf-8")
    corpo = texto.split(f"class {classe}(", 1)[-1].split("\nclass ", 1)[0]
    return set(re.findall(r"^    ([a-z_]+):\s", corpo, re.M))


NAO = "nao"  # (noqa-acento)
_SEM_LINHA = "sem linha"
_RESSALVA = "com ressalva"
_SIM_ = "sim"

_NAO_EXISTE = "nao existe no aparelho"  # (noqa-acento)
_ESCADA = (_SEM_LINHA, NAO, _NAO_EXISTE, _RESSALVA, _SIM_)

_O_APARELHO_DO_USUARIO = "dualsense"


def _resposta_de_transporte(linhas: list[dict[str, str]], lado: str) -> str:
    """A resposta de um transporte: uma das quatro de `_ESCADA`."""
    minhas = [l for l in linhas if l.get("controle") == _O_APARELHO_DO_USUARIO]
    if not minhas:
        return _SEM_LINHA
    melhor = NAO
    for linha in minhas:
        aciona = linha.get(f"{lado}_aciona", "").strip().lower()
        porque = linha.get(f"{lado}_por_que_nao_aciona", "").strip().lower()
        if aciona not in _SIM and aciona != "parcial" and porque == "nada-a-acionar":
            resposta = _NAO_EXISTE
        elif aciona == "parcial":
            resposta = _RESSALVA
        elif aciona in _SIM:
            resposta = (_RESSALVA if linha.get(f"{lado}_ressalva", "").strip()
                        else _SIM_)
        else:
            continue
        if _ESCADA.index(resposta) > _ESCADA.index(melhor):
            melhor = resposta
    return melhor


def _pior(respostas: list[str]) -> str:
    """A pior de várias respostas — o gesto responde pela metade que falta."""
    return min(respostas, key=_ESCADA.index) if respostas else _SEM_LINHA


def tabela() -> list[tuple[str, str, str, str, str, str, str]]:
    """`(gesto, abas, cabo, radio, no_perfil, por_controle, o_que_falta)`."""
    mapa = _linhas_do_mapa()
    do_perfil = _campos_do_esquema("Profile")
    do_controle = _campos_do_esquema("ControllerOverrides")
    do_controle_declarado = _campos_do_esquema("ControleDeclarado", MAQUINA)
    fora = []
    for gesto, abas in sorted(gestos_da_tela().items()):
        if gesto in NAO_E_DO_APARELHO:
            continue
        chaves = DO_APARELHO.get(gesto)
        if chaves is None:
            fora.append((gesto, ",".join(abas), "?", "?", "?", "?",
                         "gesto sem classificação — nem feature de aparelho "
                         "nem gesto de tela"))
            continue
        cabo = _pior([_resposta_de_transporte(mapa.get(c, []), "cabo")
                      for c in chaves])
        radio = _pior([_resposta_de_transporte(mapa.get(c, []), "radio")
                       for c in chaves])
        if gesto in NO_CONTROLE:
            existe = NO_CONTROLE[gesto] in do_controle_declarado
            perfil = _NO_CONTROLE if existe else NAO
            controle = _SIM_ if existe else NAO
        elif gesto in NO_ARQUIVO_DO_CONTROLE:
            fonte, funcao = NO_ARQUIVO_DO_CONTROLE[gesto]
            existe = _grava_no_fonte(RAIZ / fonte, funcao)
            perfil = _SO_POR_CONTROLE if existe else NAO
            controle = _SIM_ if existe else NAO
        else:
            campo, campo_ctrl = NO_PERFIL.get(gesto, ("", None))
            perfil = (_SO_POR_CONTROLE if campo is None
                      else _SIM_ if campo in do_perfil else NAO)
            controle = ("global" if campo_ctrl is None
                        else (_SIM_ if campo_ctrl in do_controle else NAO))
        falta = "; ".join(
            p for p in (
                f"cabo: {cabo}" if cabo in (NAO, _SEM_LINHA) else "",
                f"rádio: {radio}" if radio in (NAO, _SEM_LINHA) else "",
                "não está no perfil" if perfil == NAO else "",
                "não é por controle" if controle == NAO else "",
            ) if p)
        fora.append((gesto, ",".join(abas), cabo, radio, perfil, controle, falta))
    return fora


def classificacao_morta() -> list[str]:
    """Gestos DECLARADOS aqui que a tela já não oferece."""
    na_tela = set(gestos_da_tela())
    return sorted((set(NAO_E_DO_APARELHO) | set(DO_APARELHO)) - na_tela)


def main() -> int:
    linhas = tabela()
    mortas = classificacao_morta()
    if "--tabela" in sys.argv:
        print(f"{'gesto':18} {'abas':6} {'cabo':13} {'rádio':13} "
              f"{'perfil':16} {'controle':9} o que falta")
        print("-" * 110)
        for g, abas, cabo, radio, perfil, ctrl, falta in linhas:
            print(f"{g:18} {abas:6} {cabo:13} {radio:13} {perfil:16} "
                  f"{ctrl:9} {falta}")
        print()

    _pares, sem_texto = registro_do_fonte()
    if sem_texto:
        print(f"VERMELHO: {len(sem_texto)} `gesto(...)` dos pacotes com página ou nome que "
              f"a leitura do fonte não resolve — um gesto que esta régua não vê:")
        for linha in sem_texto:
            print(f"  {linha}")
        print()
        print("Use um literal ou uma constante de texto do módulo (`NOME = \"...\"`), "
              "própria ou importada.")
        return 1

    if mortas:
        print(f"VERMELHO: {len(mortas)} gesto(s) classificados aqui que a tela "
              f"já não oferece — a razão ficou sem dono:")
        for gesto in mortas:
            print(f"  {gesto}")
        return 1

    faltando = {linha[0]: linha[6] for linha in linhas if linha[6]}
    nova = {g: f for g, f in faltando.items() if g not in A_DIVIDA_CONHECIDA}
    fechou = [g for g in A_DIVIDA_CONHECIDA if g not in faltando]

    if nova:
        print(f"VERMELHO: {len(nova)} feature(s) da tela sem as quatro "
              f"respostas, e nenhuma está declarada:")
        for gesto, falta in sorted(nova.items()):
            abas = next(l[1] for l in linhas if l[0] == gesto)
            print(f"  [{abas}] {gesto}: {falta}")
        print()
        print("Toda feature que a tela oferece responde: cabo? rádio? no "
              "perfil? por controle? Quem não responde as quatro não está "
              "pronta — é a régua de 08/09/2026. Cure, ou declare em "
              "`A_DIVIDA_CONHECIDA` com a sprint que é dona.")
        return 1

    if fechou:
        print(f"VERMELHO: {len(fechou)} dívida(s) declarada(s) já respondem as "
              f"quatro — a declaração ficou velha e vira propaganda:")
        for gesto in sorted(fechou):
            sprint, _razao = A_DIVIDA_CONHECIDA[gesto]
            print(f"  {gesto}: tire a linha de `A_DIVIDA_CONHECIDA` e feche a "
                  f"{sprint}")
        return 1

    print(f"VERDE: {len(linhas)} feature(s) de aparelho na tela · "
          f"{len(linhas) - len(faltando)} com as quatro respostas · "
          f"{len(faltando)} em dívida declarada · "
          f"{len(NAO_E_DO_APARELHO)} gesto(s) que não são do aparelho")
    for gesto, falta in sorted(faltando.items()):
        sprint, razao = A_DIVIDA_CONHECIDA[gesto]
        print(f"  dívida: {gesto} — {falta} · {razao} · dona: {sprint}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
