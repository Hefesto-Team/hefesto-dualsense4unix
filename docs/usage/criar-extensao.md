# Sua primeira extensão

Uma extensão é uma pasta com um `hefesto-mod.json` na raiz e um processo que fala com o Hefesto pela
porta das modificações ([o contrato](../protocol/porta-das-modificacoes.md)). O Hefesto a abre fora do serviço, numa caixa, só
com as permissões que quem usa aceitou. Três comandos levam da pasta vazia à extensão no cartão.

## 1. Criar

    hefesto-dualsense4unix mod novo minha-luz

A pasta `hefesto-mod-minha-luz` nasce com:

| arquivo | o que é |
| --- | --- |
| `hefesto-mod.json` | o manifesto: id, nome, versão, a faixa da porta (`>=2,<3`), a licença e as permissões |
| `servidor.py` | o exemplo: ao abrir, pisca a luz de cada controle ligado, um por um (cabo e rádio, de P1 a P4) | <!-- ref-externa: arquivo da extensão nova, não deste repositório -->
| `hefesto_mod.py` | o kit, um arquivo só, só com a biblioteca padrão: copie, nunca edite |
| `testes/test_servidor.py` | a prova do exemplo com a porta de mentira, sem o Hefesto | <!-- ref-externa: arquivo da extensão nova, não deste repositório -->
| `LICENSE`, `pytest.ini`, `.gitignore`, `README.md`, `.github/workflows/ci.yml` | o molde de um repositório |

## 2. Conferir

    hefesto-dualsense4unix mod validar hefesto-mod-minha-luz

Lê o manifesto como o instalador o lê e diz a frase do que está errado: campo fora da forma, faixa da
porta que este Hefesto não fala, arquivo do processo que falta na pasta, `hefesto_mod.py` de uma
versão mais velha que a deste Hefesto. Nada é instalado. O conferidor do fluxo do GitHub recusa o mesmo.

Na pasta da extensão, `python3 -m pytest` roda os testes e a fronteira (a extensão só fala com o Hefesto pela porta).
No GitHub, o `.github/workflows/ci.yml` do molde chama o fluxo do projeto, que roda o mesmo comando com o Hefesto ao
lado em todo pull request e toda segunda-feira, e diz o que pesa (comentário, docstring, arquivo de lixo), sem chave
nem conta paga, também fora da organização. O que os testes pedem a mais vai em `with:` (`pacotes-do-sistema`,
`pacotes-do-python`, `variaveis`); o conferidor do Hefesto só avisa, e reprova com `conferidor-trava: true`. Numa
extensão criada antes disto, `python3 scripts/ci/extensao.py --valer <pasta>`, rodado de uma cópia do Hefesto, sobe o
kit que a pasta já leva e cria o fluxo que falta; o fluxo que a extensão já tem fica como está. <!-- ref-externa: arquivos da extensão, não deste repositório -->

O Hefesto se alcança só pela porta: o `mod validar` recusa o código da extensão que importa
`hefesto_dualsense4unix` por dentro (fora do kit) e aponta, com arquivo e linha, a importação nos testes e nas
ferramentas. O teste do molde roda a mesma régua, `python3 hefesto_mod.py fronteira`, no CI da extensão.

## 3. Instalar e ligar

    hefesto-dualsense4unix mod instalar hefesto-mod-minha-luz
    hefesto-dualsense4unix mod ligar minha-luz

A extensão aparece no cartão da aba Experimental. Ao ligar, o exemplo pisca a luz de cada controle da
lista, um por um. Se algo não abre, o que a extensão escreveu está em:

    hefesto-dualsense4unix mod diario minha-luz

O diário junta a saída do processo (o `diario()` do kit escreve nele) e os gestos que tocaram a
extensão, a linha mais nova primeiro.

## O que o kit entrega

| nome | para que serve |
| --- | --- |
| `Porta`, `RecusaDaPorta`, `abrir_a_porta` | o cliente: `await porta.pedir("luz.set", {...})`; o `error` da porta vira `RecusaDaPorta` com o `codigo` |
| `ambiente_do_hefesto`, `ler_as_opcoes` | as variáveis `HEFESTO_MOD_*` e as escolhas de quem usa, com o valor do jogo em cena |
| `fim_pelo_sinal`, `esperar_o_fim`, `rodar` | o sinal de parar do Hefesto acende o evento, a espera o aguarda; fora do Hefesto o processo sai com a frase no diário |
| `diario` | uma linha no diário da extensão |
| `ler_com_teto`, `varrer`, `lista_do_qsettings`, `Leitura` | os leitores de arquivo alheio: bytes com teto e o aviso do corte, varredura por `os.scandir` com teto de entradas e de tempo, a lista do QSettings |
| `PortaDeMentira` | uma porta de verdade num socket de mentira, com quatro controles (dois no cabo, dois no rádio), que anota cada pedido |
| `PortaDeEnsaio` | a porta do Hefesto instalado, aberta à parte com controles de mentira: recusa e responde como no uso |
| `MESAS_DE_ENSAIO`, `controles_da_mesa` | as sete mesas (`p1-cabo`, `quatro-mista`, `p2-e-p4`…) e a lista de controles de cada uma; a `PortaDeMentira` também aceita o nome da mesa |
| `desenhar_a_janela` | o HTML da janela que a pasta ganha na tela |
| `comando_do_hefesto`, `ComandoDoHefestoError` | o comando do Hefesto instalado, ou o que `HEFESTO_COMANDO` disser, e o erro de quando ele falta ou recusa |
| `Ambiente`, `SemPortaError` | o que o `ambiente_do_hefesto` devolve (a porta, a ficha, o id, as pastas de dados e de opções); sem a porta e a ficha, ele levanta `SemPortaError` |
| `xdg` | a pasta de uma variável XDG, com o padrão quando ela falta ou não é absoluta |
| `importacoes_de_dentro`, `ImportacaoDeDentro` | a régua da fronteira: cada importação de `hefesto_dualsense4unix` fora do kit na pasta, com arquivo e linha (`[]` quando não há) |
| `API_DA_PORTA`, `VERSAO_DO_KIT` | a versão da porta que o kit fala e a do próprio kit |
| `recusa_do_gatilho`, `recusa_do_padrao`, `CODIGO_DO_PEDIDO_INVALIDO` | a frase com que a porta recusaria um `gatilho.set` ou um padrão de `haptica.registrar` e `som.registrar` (`None` quando ela aceita), e o código da recusa; a `PortaDeMentira` recusa os mesmos pedidos |
| `SECAO_DO_CANAL`, `CANAL_DO_METODO`, `CODIGO_DA_SECAO` | a seção da tela em que cada método escreve e o código da recusa quando ela não está com a extensão; a `PortaDeMentira` cobra a mesma tabela |
| `MODOS_DO_GATILHO`, `FIM_DEPOIS_DO_INICIO`, `MODOS_DE_DEPURACAO_DO_GATILHO` | os modos do gatilho com a faixa de cada parâmetro, os modos em que o fim vem depois do início e os modos de depuração que o `Custom` recusa |
| `GOLPES_POR_PADRAO`, `DURACAO_MAXIMA_MS`, `PADROES_POR_EXTENSAO`, `PRAZO_DO_PREPARO_S` | os tetos do contrato: golpes por padrão, a duração de um golpe, os padrões por extensão e o prazo do `preparar` |

`python3 hefesto_mod.py versao` diz a versão do kit. Quando o Hefesto traz um kit novo, a cópia velha da pasta é a que
o `mod validar` acusa, e também a cópia editada, que diz o mesmo número e não é igual. O kit 5 muda a espera do
`porta.pedir`: a tarefa cancelada no instante em que a resposta chega para, também no Python 3.10 e no 3.11.

### Ver a janela sem instalar

    hefesto-dualsense4unix mod desenhar hefesto-mod-minha-luz --saida janela.html

O arquivo leva o HTML da janela da extensão, o mesmo que a aba Experimental monta depois do `mod instalar`, sem a folha
de estilo da tela. Na janela partida em abas, `--aba <nome>` escolhe a que nasce aberta. No teste,
`kit.desenhar_a_janela(pasta)` devolve o mesmo texto; a aba é o segundo argumento.

### Ensaiar na porta de verdade

Na pasta da extensão, abra o ensaio e espere a linha `"diario": "pronta"`:

    touch /tmp/eventos.jsonl
    hefesto-dualsense4unix mod ensaio --socket /tmp/ensaio.sock --eventos /tmp/eventos.jsonl &

No mesmo terminal, abra a extensão (a porta confere de quem ela descende); o `Ctrl+C` a fecha e o `kill %1` fecha o
ensaio:

    HEFESTO_MOD_SOCKET=/tmp/ensaio.sock HEFESTO_MOD_FICHA=ficha-de-ensaio python3 servidor.py

O ensaio abre a porta do Hefesto com controles de mentira, longe do serviço e dos aparelhos, e escreve cada pedido na
saída, uma linha em JSON cada, com o resultado ou a recusa. As permissões são as do manifesto (ou as de
`--permissao`). `--mesa` escolhe os controles, e `--modos` o modo de cada um, em rodízio: `dualsense`, `xbox`,
`navegacao` (mouse e teclado), `nativo` ou `steam_input`. O arquivo de eventos já existe quando o ensaio abre e é
seguido ao vivo, uma linha por vez, na ordem; a de botão e a de movimento esperam a extensão assinar o tópico, e as de
baixo esperam com elas:

    {"jogador": 1, "botao": "cross"}
    {"jogador": 1, "botao": "cross", "apertado": false}
    {"jogador": 2, "giro": [90, 0, 0], "acel": [0, 1, 0]}
    {"jogador": 1, "secao": "luz", "modo": "extensao:minha-luz"}

No teste, o mesmo ensaio é um contexto:

    async with kit.PortaDeEnsaio("quatro-mista", pasta=pasta) as ensaio:
        porta = await kit.abrir_a_porta(kit.ambiente_do_hefesto(ensaio.ambiente()))
        await ensaio.apertar(ensaio.controles[0]["uniq"], "cross")

`ensaio.pedidos_de("luz.set")` e `ensaio.recusas_de("luz.set")` dizem o que chegou. Onde o Hefesto não está instalado,
`HEFESTO_COMANDO` diz como abri-lo.

### A seção entregue

A extensão que declara `modos_de_aba` só escreve no controle em que quem joga entregou a ela aquela seção (Controles,
Gatilhos, Iluminação ou Vibração); fora dela, a porta recusa com `-32013`. A que não declara escreve em toda seção que
não esteja no modo de outra extensão. A `PortaDeMentira` cobra o mesmo: lê o `hefesto-mod.json` ao lado do kit, começa
com toda seção em automático, e o teste a entrega com `mentira.entregar(uniq, "luz")` (no ensaio,
`await ensaio.entregar(uniq, "luz")`).

## O que a extensão pode e o que não pode

A extensão só faz o que o manifesto pede e quem usa aceitou: `ler:conexao` para a lista de controles,
`escrever:luz` para a luz. Os `uniq` que a extensão recebe são apelidos (`ctl-` e 20 letras), nunca o endereço
do aparelho, e valem nos quatro controles. O árbitro do serviço decide quando dois pedidos disputam a
mesma luz (`{status: "coberto"}`).

## A porta numa tela

Cada método que escreve no controle leva o `uniq` do controle a que se dirige, do P1 ao P4, no cabo e no rádio. A
forma dos campos e da resposta está no [contrato](../protocol/porta-das-modificacoes.md#os-métodos).

| o que a extensão quer | o método | a permissão |
| --- | --- | --- |
| apresentar-se (a primeira palavra) | `mod.ola` | a ficha e o `SO_PEERCRED` |
| abrir o aparelho declarado (a primeira e única palavra) | `aparelho.abrir` | `aparelhos` e o aparelho declarado |
| ouvir eventos | `eventos.assinar` | `ler:<tópico>` para cada um |
| parar de ouvir | `eventos.desassinar` | os tópicos já assinados pela conexão |
| a lista dos controles | `controles.lista` | `ler:conexao` |
| o desenho do controle | `arte.controle` | `ler:conexao` |
| a cor da luz | `luz.set` | `escrever:luz` |
| a luz que pulsa | `luz.pulso` | `pedir:luz.pulso` |
| as luzes de jogador | `leds.set` | `escrever:leds` |
| a luz do microfone | `luz_do_mic.set` | `escrever:luz_do_mic` |
| vibrar | `vibracao.set` | `escrever:vibracao` |
| a força da vibração | `vibracao.escala` | `escrever:vibracao` |
| o gatilho adaptativo | `gatilho.set` | `escrever:gatilho` |
| guardar um toque de háptica | `haptica.registrar` | `escrever:haptica` |
| tocar a háptica | `haptica.tocar` | `escrever:haptica` |
| guardar um som | `som.registrar` | `escrever:som` |
| tocar o som no controle | `som.tocar` | `escrever:som` |
| o som do jogo no corpo do controle | `corpo.ligar` | `escrever:corpo` |
| o alto-falante do controle | `alto_falante.ligar` | `escrever:alto_falante` |
| o peso da mira | `mira.peso` | `escrever:mira` |
| ligar ou desligar a mira | `mira.ligada` | `escrever:mira` |
| o controle como mouse e teclado | `acessivel.ligar` | `pedir:acessivel` |
| publicar um evento | `eventos.publicar` | `publicar:<tópico>` |
| o estado dos acessórios na janela | `acessorios.estado` | `ler:acessorios.gesto` ou `publicar:acessorios.estado` |
| responder a uma mensagem da página | `extensao.resposta` | a mensagem `para` ser desta extensão e estar à espera |
| a lista de jogos do lançador | `lancador.jogos` | `lancador` |
| abrir um jogo do lançador | `lancador.abrir` | `pedir:lancador.abrir` |
| ligar a chave do jogo | `chave.ligar` | a `chave` no manifesto instalado |
| ver a tela do jogo | `tela.ver` | `ler:jogo.tela` |
| parar de ver a tela | `tela.parar` | `ler:jogo.tela` |
| achar um valor na memória do jogo | `memoria.varrer` | `ler:jogo.memoria` |
| estreitar a busca na memória | `memoria.refinar` | `ler:jogo.memoria` |

## Uma extensão de lançador

    hefesto-dualsense4unix mod novo meu-emulador --tipo lancador

Ela não tem processo: o Hefesto roda o `leitor.py` numa caixa só de leitura e sem rede, quando uma das `fontes` muda, e lê o JSON que ele imprime. Troque a `PASTA`, as `EXTENSOES` e o `COMANDO` no leitor, e as `fontes`, os `comandos` e as `janelas` no manifesto.

- Cada jogo sai com a `chave`, que nunca muda, e o `nome`; `caminho`, `titulo_do_jogo`, `janela`, `abrir` e `instalado` são opcionais.
- O emulador abre tudo numa janela só, então o que separa um jogo do outro é o `titulo_do_jogo`. O jogo sem título fica no perfil «todos os jogos».
- Com `atalhos_dos_jogos: true`, cada jogo instalado com `abrir` ganha um atalho no menu. O `mod validar --ler-os-jogos` diz quais ficariam sem, e por quê.
- `mod validar <pasta> --ler-os-jogos --casa <casa> --json` roda o leitor na caixa com a pasta `<casa>` como HOME e devolve os jogos lidos (`{"estado", "erros", "jogos"}`): o teste da extensão prova a leitura numa casa de mentira, sem importar o Hefesto. A casa em `/run`, que a caixa esconde, é recusada.
- O lançador que guarda a configuração de cada jogo num arquivo próprio pode declarar o `aplicador`: o Hefesto diz os pares de ambiente do ajuste e a extensão os grava e os tira no formato do lançador. As `fontes` dele são as pastas desses arquivos, e só nelas ele escreve. O pedido, a resposta e as três ações estão no [contrato](../protocol/porta-das-modificacoes.md#o-aplicador-no-manifesto).

## Uma extensão de feature

É a de processo, do primeiro caminho, com uma função nova para o controle.

- As `opcoes` do manifesto viram a janela «Configurar». A tela grava, e a extensão lê pelo `ler_as_opcoes`; quem assina `jogo.identidade` relê quando o jogo troca.
- O `agora` mostra na janela o que a extensão publica em `acessorios.estado`.
- Todo evento de controle diz o `uniq` e o `jogador`: o código serve do P1 ao P4, no cabo e no Bluetooth.
- São até 12 escritas por segundo em cada controle. Vence o pedido mais forte, e no Modo Nativo a porta recusa com `-32011`: leia a recusa e não insista.

Os campos e as permissões estão no [contrato](../protocol/porta-das-modificacoes.md).

## Os outros comandos

| comando | o que faz |
| --- | --- |
| `mod desenhar <pasta>` | escreve num arquivo a janela que a extensão ganha na tela |
| `mod ensaio <pasta>` | abre a porta com controles de mentira, para ensaiar a extensão sem o serviço |
| `mod listar` | as extensões instaladas e o estado de cada uma |
| `mod permissoes <id>` | o que a extensão instalada pede, uma linha por permissão |
| `mod desligar <id>` | desliga; o serviço para o processo da extensão |
| `mod atualizar <id>` | baixa de novo; se a versão nova pede permissão nova, a extensão desliga até o «sim» |
| `mod voltar <id>` | devolve a versão de antes da atualização, com as permissões e as opções de então |
| `mod de-fabrica` | traz as extensões que o install traz; a removida só volta com `--de-novo <id>` |
| `mod sem-caixa <id>` | sem o `bwrap`, deixa a extensão rodar sem caixa, com tudo o que você pode |
| `mod remover <id>` | para, apaga o código, os dados e a linha do registro, e confere os três |

## E o plugin de antes?

O plugin em Python saiu do serviço em 14/12/2026; os arquivos de quem o usava seguem na pasta `plugins`, e o serviço
avisa no diário quantos não carregam mais. O caminho é a extensão: a luz do microfone é o `luz_do_mic.set` e o perfil
que saiu vem no `perfil_de_antes` do `perfil.trocou`.
