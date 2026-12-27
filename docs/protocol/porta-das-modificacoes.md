# A porta das modificações

O contrato entre uma modificação e o serviço.
Versão da porta: **2** (`API_DAS_MODIFICACOES`, em `src/hefesto_dualsense4unix/mods/__init__.py`). A faixa
`">=1,<3"` aceita a 1 e a 2. O que entrou na 2 sem mudar a faixa: a extensão que o pede declara a permissão nova, e o
Hefesto que não a conhece recusa o manifesto com a frase.

| entrou na porta 2 | desde |
| --- | --- |
| o `aviso` do manifesto e o `lancador.jogos` (a própria 2) | 19/10/2026 |
| o `lancador.abrir`, o `mira.ligada`, o `vibracao.escala` e o tópico `jogo.estilo` | 14/11/2026 | <!-- ref-externa: método da porta das extensões, não do daemon -->
| o `corpo.ligar`, o `responde` das ações e o campo `em_cena` do `perfil.trocou` (um campo a mais: quem não o lê segue igual) | 16/11/2026 | <!-- ref-externa: método da porta das extensões, não do daemon -->
| o `alto_falante.ligar` | 29/11/2026 | <!-- ref-externa: método da porta das extensões, não do daemon -->
| o `acessivel.ligar` | 03/12/2026 | <!-- ref-externa: método da porta das extensões, não do daemon -->
| o `luz_do_mic.set` e o campo `perfil_de_antes` do `perfil.trocou` (um campo a mais: quem não o lê segue igual) | 14/12/2026 | <!-- ref-externa: método da porta das extensões, não do daemon -->
| o `jogo` do `perfil.trocou` e a `chave` do `jogo.identidade` nomeiam o jogo sem appid pela `janela` que a extensão declarou, numa fonte só, e essa janela põe o jogo em cena com a extensão viva (o mesmo campo, com valor onde antes vinha `null`) | 15/12/2026 |
| a linha de ponte do `jogo.memoria` (`{nome, ponte, hz}`, lida da caixa postal HP1 do prefixo) e o `modulo` do `memoria.varrer` | 20/12/2026 |
| o tipo `nativo` das opções, o `dualsense_nativo` e a `rota_do_proton` do `jogo.identidade` e as `trilhas` do `acessorios.estado` (campos a mais: quem não os lê segue igual) | 20/12/2026 |
| o `lugar` das opções (`topo`: o deslizante sobe à faixa dos selos) | 20/12/2026 |

## Os campos do manifesto

O `hefesto-mod.json` aceita só estes campos; o que não está aqui recusa o manifesto. Cada linha diz o campo em uma
frase e aponta a seção que o explica.

| campo | o que é | onde |
| --- | --- | --- |
| `id` | a identidade: minúsculas, dígitos, `-` e `_`, até 32; é o nome da pasta e do registro | «O cabeçalho do manifesto» |
| `nome` | o nome que a tela mostra | «O cabeçalho do manifesto» |
| `versao` | a versão da extensão, números separados por ponto | «O cabeçalho do manifesto» |
| `api` | a faixa da porta que a extensão fala (`">=2,<3"`) | «O cabeçalho do manifesto» |
| `hefesto` | a versão mínima do Hefesto que a extensão exige | «O Hefesto que a extensão pede» |
| `licenca` | o identificador SPDX da licença | «O cabeçalho do manifesto» |
| `descricao` | uma frase do que a extensão faz, até 400 letras | «O cabeçalho do manifesto» |
| `aviso` | o aviso que a pessoa lê antes do «sim» | «O aviso do manifesto» |
| `icone` | o ícone da extensão | «O ícone e a cor da extensão» |
| `cor` | a cor da extensão | «O ícone e a cor da extensão» |
| `tipos` | `processo`, `lancador` e `tema`, um ou mais | «O cabeçalho do manifesto» |
| `processo` | o comando que o supervisor abre, com o tipo `processo`, e as pastas da `HOME` em que ele lê e escreve | «O que o filho recebe» e «As pastas do processo» |
| `preparar` | o comando que prepara a extensão uma vez, fora da caixa, com prazo de 600 s; passado o prazo, o grupo de processos recebe o `SIGKILL` e a extensão fica instalada e desligada | «O preparo da extensão» |
| `desfazer` | o comando que desfaz o preparo, na remoção | «O preparo da extensão» |
| `permissoes` | o que a extensão pede à porta; cada uma é uma linha do «sim» | «As permissões» |
| `opcoes` | as escolhas que a janela da extensão mostra e grava | «A janela da extensão (o que o manifesto declara)» |
| `agora` | o que a coluna «Agora» mostra ao vivo | «A janela da extensão (o que o manifesto declara)» |
| `conexoes` | o mapa das conexões que a coluna «Agora» desenha | «A janela da extensão (o que o manifesto declara)» |
| `parar_tudo` | o botão «Parar tudo», sempre à vista | «A janela da extensão (o que o manifesto declara)» |
| `chave` | a opção `ligado` que liga e desliga a extensão pela janela | «A janela da extensão (o que o manifesto declara)» |
| `abas` | a ordem das abas da janela | «A janela da extensão (o que o manifesto declara)» |
| `acoes` | os botões de ação da janela | «As ações, os aparelhos e o controle livre» |
| `aparelhos_acoes` | as ações de cada aparelho | «As ações, os aparelhos e o controle livre» |
| `aparelhos_controles` | os controles que só um aparelho tem | «As ações, os aparelhos e o controle livre» |
| `pagina` | a página própria da extensão | «A página da extensão» |
| `lancador` | o lançador de jogos: rótulo, comandos, janelas, leitor, fixador, configurador e aplicador | «O bloco `lancador` do manifesto» |
| `tema` | o tema da interface | «A extensão de tema» |
| `aparelhos` | os aparelhos USB e HID que entram na caixa | «Os aparelhos da caixa (o que o manifesto declara)» |
| `portas` | as portas de rede da caixa | «As portas da caixa com rede (o que o manifesto declara)» |
| `substitui` | as extensões que esta substitui | «A extensão que substitui outra» |
| `leva_dados` | os dados que passam da substituída para esta | «A extensão que substitui outra» |
| `estilos` | os estilos de jogo que a extensão traz inteiros, que só aparecem com a extensão ligada | «Os estilos que a extensão pede» |
| `receitas_de_ambiente` | as receitas de ambiente dos jogos da extensão, valendo com a extensão ligada | «Os estilos que a extensão pede» |
| `modos_de_aba` | o modo que a extensão acrescenta a uma aba | «O modo de aba (o que o manifesto declara)» |
| `carregador` | o carregador de mod que o jogo recebe com a chave «Memória» ligada, da lista fechada (hoje `ue4ss`) | «A janela da extensão (o que o manifesto declara)» |
| `gesto` | o ato que a extensão oferece na lista dos gestos do PS, com o `rotulo` | «O gesto da extensão (o que o manifesto declara)» |
| `mao` | o id da `escolha` entre «Direita» e «Esquerda» que diz a mão, pela qual a janela espelha os glifos | «A janela da extensão (o que o manifesto declara)» |
| `agora_em` | onde o `agora` mora: `coluna` ou `faixa`; sem ele, a regra dos pedaços de coluna | «A janela da extensão (o que o manifesto declara)» |

## O cabeçalho do manifesto

`id`, `nome`, `versao`, `api`, `licenca` e `tipos` são exigidos; `descricao` é opcional. O `id` é a identidade da
extensão (minúsculas, dígitos, `-` e `_`, até 32) e nomeia a pasta do código, a dos dados e a linha do registro; o
`nome` é o que a tela mostra. A `versao` são números separados por ponto, e o «Atualizar» compara as versões. A
`api` é a faixa da porta que a extensão fala (`">=2,<3"`): fora da faixa, o manifesto é recusado com a frase. A
`licenca` é um identificador SPDX (`GPL-3.0-or-later`, `MIT`). Os `tipos` são `processo` (o supervisor abre um
processo, com o bloco `processo`), `lancador` (com o bloco `lancador` e a permissão `lancador`) e `tema` (com o
bloco `tema`), sem repetir; o tipo e o bloco andam juntos. A `descricao` é uma frase de até 400 letras, que a
vitrine e a janela mostram. O `hefesto-dualsense4unix mod novo <id>` cria a extensão de processo; com
`--tipo lancador`, a de lançador, com um leitor de exemplo e o teste dele.

## O que o filho recebe

O supervisor abre o processo com este ambiente, e com mais nada da sessão:

| variável | o que é |
| --- | --- |
| `HEFESTO_MOD_SOCKET` | o caminho da porta, `$XDG_RUNTIME_DIR/hefesto-dualsense4unix/mods.sock` |
| `HEFESTO_MOD_FICHA` | a ficha desta execução (aleatória, nova a cada abertura) |
| `HEFESTO_MOD_ID` | o `id` do manifesto |
| `HEFESTO_MOD_DADOS` | a pasta gravável da modificação |
| `HEFESTO_MOD_OPCOES` | o `opcoes-de-agora.json`: as escolhas de quem usa que valem agora, com o valor do jogo em cena por cima, numa pasta que a caixa recebe só de leitura |
| `HEFESTO_MOD_API` | a versão da porta que este Hefesto fala |
| `HEFESTO_MOD_FONTES` | só com `processo.fontes`: as pastas declaradas que entraram na caixa, em caminhos absolutos, separadas por `:` («As pastas do processo») |
| `HEFESTO_MOD_JOGOS` | só com a permissão `jogos`: as pastas `steamapps` de toda biblioteca da Steam, separadas por `:`; na caixa, cada uma aparece só de leitura, mesmo a que mora na `HOME` |

O diretório de trabalho é a pasta do código, que dentro da caixa é só de leitura. A saída e o erro do
processo vão para o diário da extensão, que mora numa pasta do supervisor, fora de
`HEFESTO_MOD_DADOS`: a extensão não o abre. Ele fica em até 1 MiB: a escrita que passaria disso tira
antes a metade velha.

### As pastas do processo (o que o manifesto declara)

O processo grava em `HEFESTO_MOD_DADOS`, e o resto da `HOME` não existe na caixa dele. A extensão que precisa ler e
gravar a pasta de um programa (os ajustes de um jogo, por exemplo) a declara em `processo.fontes`, depois da 0.9.6.0:

```json
"processo": {"executar": ["python3", "-I", "ponte.py"],
             "fontes": [".local/share/um-jogo/profiles", "$XDG_CONFIG_HOME/um-jogo/settings"]}
```

- **A forma:** uma lista de até 16 textos, com a validação das `fontes` do `configurador` («O leitor no manifesto») e
  mais uma regra: só vale a **pasta de dados de um programa**, cujo último pedaço é `profile`, `profiles`, `perfis`,
  `save`, `saves`, `savedata`, `savegames`, `savestates`, `states`, `screenshots`, `settings` ou `presets`, abaixo da
  pasta do programa (`.config/<programa>`, `.local/share/<programa>`, `.var/app/<id>`) ou de uma pasta visível. Valem os
  prefixos `$XDG_CONFIG_HOME/` e `$XDG_DATA_HOME/`; o `*` não. A pasta do programa inteira, a de versões ou de plugins e
  o que está em «O que nenhuma peça escreve» recusam o manifesto. Sem o campo, ou com a lista vazia, nada muda.
- **Na caixa:** cada pasta entra gravável, no mesmo caminho dentro da `HOME`, com tudo o que há debaixo dela. Só pasta:
  o arquivo declarado não entra. A pasta que toca uma biblioteca da Steam, por cima ou por dentro, fica de fora.
- **O que se confere é o que se monta:** o Hefesto abre a pasta pedaço a pedaço, sem seguir atalho, e a caixa monta o
  descritor aberto (`bwrap --bind-fd`, do bubblewrap 0.10 e das correções de segurança dos mais antigos). Com um bwrap que
  não o tem, nenhuma pasta entra e o processo abre sem elas (o diário do Hefesto diz `mods_bwrap_sem_o_descritor`, e o
  `doctor.sh` avisa). Montar `/proc/self/fd/<n>` no lugar não serve: o descritor fica aberto para o processo, que por ele
  sai da caixa.
- **A que não existe** na hora de abrir fica de fora, e o processo abre assim mesmo. Ela só aparece na próxima abertura
  do processo. Para alcançar o que nasce depois (o perfil novo de um jogo), declare a pasta de cima, que já existe.
- **O atalho (link)** na pasta declarada, ou em qualquer pedaço do caminho até ela, deixa a pasta de fora, mesmo quando
  leva a um lugar que caberia nas `fontes`. O link dentro da pasta só abre se o alvo também estiver na caixa.
- **O que entrou** está em `HEFESTO_MOD_FONTES`. Confira ali antes de gravar: a `HOME` da caixa é de memória, e o que se
  escreve no caminho de uma pasta que ficou de fora some quando o processo fecha.
- **O «sim»** lista cada pasta numa linha própria («Ler e escrever em ~/.local/share/um-jogo/profiles.»), com o prefixo
  do XDG já resolvido. O «sim» dado às `fontes` do leitor, do fixador ou do configurador não vale para o processo, e a
  versão que acrescenta ou troca uma pasta pede o «sim» de novo.

Com `rede:local` ou `rede:internet`, o que o processo lê nessas pastas pode sair do computador: declare a menor pasta que
serve. O Hefesto até a 0.9.6.0 recusa o manifesto com `processo.fontes`: declare em `hefesto` a versão seguinte. A pasta
que uma extensão ligada escreve (as `fontes` do processo, do fixador, do configurador e do aplicador, com o `*` e o
arquivo solto) não serve de origem para a ROM de um atalho de menu nem para o comando que o atalho ou o `lancador.abrir`
abre.

**O que nenhuma peça escreve.** O processo, o fixador, o configurador e o aplicador não declaram, nem por cima nem por
dentro, o que a sessão ou a Steam executa: os ambientes de janela (`.config/plasma-workspace`, `cosmic`, `sway`, `hypr`,
`i3`, `.local/share/gnome-shell` e afins), os terminais, os shells, os editores, o `git`, os gerenciadores de pacote, os
navegadores, a `.local/share/Steam`, a `.var/app/com.valvesoftware.Steam` e qualquer caminho com `compatibilitytools.d`,
`steamapps`, `autostart`, `applications` ou `systemd`. O leitor, que só lê e roda sem rede, segue podendo. A lista mora
em `FONTES_QUE_SO_SE_LEEM`.

Como nenhuma lista de nomes fecha, valem mais duas regras (26/12/2026): `.ssh`, `.gnupg`, `.pki`, `.mozilla`,
`.thunderbird`, `keyrings` e `kwalletd` são recusados em qualquer altura do caminho, também para o leitor, e o que está
em `snap/<programa>/<revisão>/` se confere como a `HOME` que ele é por dentro. Na hora de montar, a pasta de quem
escreve fica de fora se ela, uma pasta logo dentro dela ou uma acima tem a marca de um navegador ou de um editor
(`MARCAS_DE_NAVEGADOR_OU_EDITOR`: `cookies.sqlite`, `key4.db`, `logins.json`, `Login Data`, `globalStorage/state.vscdb` e
afins), chame-se como se chamar.

**As fontes que entram na caixa**, depois da 0.9.6.0, valem igual para o leitor, o fixador, o configurador e o aplicador:

- O caminho em `.var/app/<id>` também se confere como a `HOME` que ele é por dentro (`config` é `.config`, `data` é
  `.local/share`): `.var/app/<id>/config/autostart` é recusado como `.config/autostart`. Quem escreve não declara o `<id>`
  inteiro, nem o `config` ou o `data` dele: declare a pasta do programa (`.var/app/<id>/config/dolphin-emu`).
- O atalho (link) é resolvido antes, a regra vale sobre o destino, e a caixa monta o descritor aberto. Com um bwrap sem
  `--bind-fd`, nenhuma fonte entra, e o diário do Hefesto diz `mods_bwrap_sem_o_descritor`.
- Cada caixa recebe até 512 fontes abertas; o que passa disso fica de fora, e o diário do Hefesto diz
  `mods_fontes_demais`. Quem tem muitos arquivos declara a pasta, não o `*`.
- Quem escreve não recebe a pasta que toca uma biblioteca da Steam, por cima ou por dentro.

## O enquadramento

É o mesmo do IPC principal: um objeto JSON-RPC 2.0 por linha, terminado em `\n`, com até 64 KiB por
pedido. A conexão começa obrigatoriamente com `mod.ola`. Qualquer outra primeira palavra, uma ficha
desconhecida ou um processo que não foi o supervisor que abriu fecham a conexão.

## Os métodos

| método | params | pede | resposta |
| --- | --- | --- | --- |
| `mod.ola` | `{ficha}` | a ficha e o `SO_PEERCRED` | `{id, api, permissoes}` |
| `eventos.assinar` | `{topicos: [...], dedos?}` | `ler:<tópico>` para cada um | `{assinados}` |
| `eventos.desassinar` | `{topicos: [...]}` | os tópicos já assinados pela conexão | `{desassinados}` |
| `luz.set` | `{uniq, rgb: [r, g, b], brilho?, ate_ms?, efeito?}` | `escrever:luz` | o resultado do `led.set` com `devolve: true`, ou `{status: "coberto", vence}` |
| `vibracao.set` | `{uniq, fraco, forte, ate_ms?, efeito?}` (0 a 255) | `escrever:vibracao` | o resultado do `rumble.set`, ou `{status: "coberto", vence}` |
| `gatilho.set` | `{uniq, lado: esquerdo\|direito, modo, params, ate_ms?, efeito?}` (o `modo` e os `params` de «Os modos do gatilho») | `escrever:gatilho` | o resultado do `trigger.set` com `devolve: true`, ou `{status: "coberto", vence}` |
| `haptica.registrar` | `{id, golpes: [[inicio_ms, dura_ms, frequencia_hz, amplitude]], repete?}` (o teto em «O teto e o mais forte») | `escrever:haptica` | `{status}` <!-- ref-externa: método da porta das extensões, não do daemon --> |
| `haptica.tocar` | `{uniq, id, forca (0 a 1), lado: esquerdo\|direito, bpm?, ate_ms?, efeito?}` | `escrever:haptica` | `{status, pelo_motor}` <!-- ref-externa: método da porta das extensões, não do daemon --> |
| `som.registrar` | `{id, golpes: [...]}` (como o da háptica; o teto em «O teto e o mais forte») | `escrever:som` | `{status}` |
| `som.tocar` | `{uniq, som: <id>\|recorte, volume (0 a 1), t?, dura_s? (0,05 a 5), efeito?}` | `escrever:som` | `{status}` |
| `leds.set` | `{uniq, mascara (0 a 31), ate_ms, efeito?}` | `escrever:leds` | `{status}` |
| `luz_do_mic.set` | `{uniq, aceso: true\|false\|null, ate_ms?, efeito?}` (`null` devolve a luz ao Hefesto, que volta a mostrar o mudo; o fim do prazo também; com o microfone aberto, `false` recusa com `-32011` e `data: {vence: "microfone", canal: "luz_do_mic"}`, e o `false` que já valia cai quando o microfone abre) | `escrever:luz_do_mic` | `{status}` | <!-- ref-externa: método da porta das extensões, não do daemon -->
| `mira.peso` | `{uniq\|"todos", ganho (0,3 a 1), ate_ms (até 10000)}` | `escrever:mira` | `{status}` |
| `mira.ligada` | `{uniq\|"todos", ligada: true\|false}` | `escrever:mira` | `{status, ligada}` | <!-- ref-externa: método da porta das extensões, não do daemon -->
| `vibracao.escala` | `{uniq, escala (0 a 1)}` | `escrever:vibracao` | `{status, escala}` |
| `corpo.ligar` | `{uniq, som_no_corpo? (0 a 1), gatilhos?: {tipo, forca (0 a 1)}, ate_ms (1 a 10000)}` | `escrever:corpo` | `{status, corpo?, motivo?}` | <!-- ref-externa: método da porta das extensões, não do daemon -->
| `alto_falante.ligar` | `{uniq, fonte?: jogo\|tudo, volume? (0 a 1), ate_ms (1 a 10000)}` | `escrever:alto_falante` | `{status, alto_falante?, motivo?}` | <!-- ref-externa: método da porta das extensões, não do daemon -->
| `acessivel.ligar` | `{mao: direita\|esquerda\|desligada, ate_ms (1 a 2000), cursor?: {velocidade (1 a 12)}, rolagem?: {segurando?, velocidade? (1 a 5)}, botoes?: {<botão>: <ação>}, auto_clique?: {acao?, inicio_cps, teto_cps, ate_o_teto_ms, acelera?, curso_ate_o_teto?, ativar?}}` | `pedir:acessivel` | `{status, mao, cps_maximo, valendo?, estado?, atende?, modo?}` | <!-- ref-externa: método da porta das extensões, não do daemon -->
| `eventos.publicar` | `{topico, dados}` | `publicar:<tópico>` | `{publicado}` |
| `acessorios.estado` | `{ligado?, nivel (0 a 10), perfil?, aparelhos: [...], conexoes: [...], ajustes?, linhas?, presentes?, situacao?, leituras?, maximos?, valores?, trilhas?}` | `ler:acessorios.gesto` ou `publicar:acessorios.estado` | `{recebido}` |
| `luz.pulso` | `{uniq, cor: [r, g, b], cor_quente?, fundo (0 a 1), periodo_s}` ou `{uniq, parar: true}` | `pedir:luz.pulso` | `{aplicado, motivo, periodo_s?}` |
| `lancador.jogos` | `{jogos: [{chave, nome, abrir: [...], janela?}]}` | `lancador` | `{recebidos}` |
| `lancador.abrir` | `{chave}` | `pedir:lancador.abrir` | `{aberto, chave}` |
| `controles.lista` | `{}` | `ler:conexao` | `{controles: [{uniq, jogador, cor?, luz?, tom?, luz_forte_do_jogador?, modelo, transporte}]}` |
| `arte.controle` | `{modelo?}` | `ler:conexao` | `{modelo, svg, pecas, barra}` |
| `chave.ligar` | `{}` | a `chave` no manifesto instalado | `{ligada}` |
| `tela.ver` | `{tela?: {regioes: [...]}}` | `ler:jogo.tela` | `{status}` |
| `tela.parar` | `{}` | `ler:jogo.tela` | `{status}` |
| `memoria.varrer` | `{tipo, valor}` | `ler:jogo.memoria` | `{token, contagem}`, e o `endereco` quando sobra um | <!-- ref-externa: método da porta das extensões, não do daemon -->
| `memoria.refinar` | `{token, comparacao, valor}` | `ler:jogo.memoria` | `{token, contagem}`, e o `endereco` quando sobra um | <!-- ref-externa: método da porta das extensões, não do daemon -->
| `extensao.resposta` | `{para: id, dados}` (até 64 KB) | a mensagem `para` ser desta extensão e estar à espera | `{entregue: true}` | <!-- ref-externa: método da porta das extensões, não do daemon -->
| `aparelho.abrir` | `{ficha, no}`, primeira e única palavra da conexão | `aparelhos` e o aparelho declarado | `{no}`, com o descritor do nó junto (`SCM_RIGHTS`) |

O `uniq` que a extensão recebe (na lista, em todo envelope e em todo evento) é um apelido do controle, `ctl-` e 20
letras hexadecimais, e não o endereço do aparelho: o HMAC-SHA256 do endereço com uma chave da casa
(`mods-apelidos.chave`, `0600`, ao lado do registro) e o `id` da extensão. Cada extensão tem o seu, o mesmo depois
de reiniciar, nos quatro controles, no cabo e no rádio; a porta traduz de volta todo campo `uniq` que a extensão
manda (as escritas, o `mira.peso`, o que a extensão publica). `""` e `"todos"` passam como estão
(`Apelidos` em `src/hefesto_dualsense4unix/mods/porta.py`).

Nada do que a porta entrega traz o `uniq` do serviço nem forma de endereço (seis pares hexadecimais separados por
`:`, ou os doze colados, a forma do `uniq` do serviço, em qualquer caixa), em resposta, evento ou erro (desde
03/12/2026): a troca vale na linha inteira, na saída única da porta, já na primeira linha do controle que acaba de
chegar. Os doze só de algarismos saem trocados quando são de um controle; o número que não é fica. O `aplicado_em` e o `guardado_em` do resultado de uma escrita trazem apelidos, os mesmos da
`controles.lista` de quem pediu, e o apelido lido ali serve de `uniq` no pedido seguinte. O controle sai como apelido
em qualquer campo, em item de lista, em chave de objeto e no meio de um texto (a frase de um erro); o de `uniq` sem
forma de endereço sai trocado quando aparece como palavra inteira. O endereço que não é de controle ligado (o do
controle que saiu, em `guardado_em`, ou o de um adaptador) sai como o apelido que esta extensão teria para ele: o do
controle que voltar é o mesmo, e o de um adaptador não volta a nada. Quem ainda não se apresentou (`mod.ola`) recebe,
no lugar de todo trecho com forma de endereço, a marca fixa `ctl-sem-extensao`. Vale também para o `id` do pedido,
que a resposta repete: o `id` com forma de endereço volta trocado. A porta montada sem os apelidos falha
fechada: toda conexão recebe a marca, nunca a linha como veio; o serviço monta a porta sempre com eles
(o teste `test_todo_lugar_do_servico_que_monta_a_porta_da_apelidos`, em [`test_a_extensao_recebe_um_apelido_do_controle.py`](https://github.com/Hefesto-Team/hefesto-dualsense4unix/blob/c0d5ee7b0f/tests/unit/test_a_extensao_recebe_um_apelido_do_controle.py)).

O `mira.peso` (ensaio) multiplica o giro de um controle, ou de todos, pelo ganho, até o prazo: na máscara Xbox, a
deflexão do analógico e o cursor que o giro move; na máscara DualSense, os três eixos do giro que o pad virtual
recebe. Sem pedido, a janela do movimento passa byte a byte. Com mais de um pedido, vale o menor ganho. O ganho
volta a 1 no prazo, quando a extensão sai da porta, no «Parar tudo», quando o jogo fecha e quando a seção Controles
do controle deixa de ouvir a extensão; só vale no controle cuja seção Controles ouve a extensão, pela regra das duas
classes em «O modo de aba» (`todos` são esses), e sem nenhum recusa (`-32013`). Num jogo com anticheat (pela lista do appid e pelos marcadores da pasta do jogo na biblioteca Steam), o pedido recusa
(`-32013`) até a chave «Peso
da mira» do jogo estar gravada, com o aviso do risco à conta visto, em `peso_da_mira_dos_jogos.json`.

O `mira.ligada` (desde 14/11/2026) liga e desliga o giroscópio de um controle, ou de `todos`, enquanto a extensão <!-- ref-externa: método da porta das extensões, não do daemon -->
vale, com as guardas do `mira.peso`: só no controle cuja seção Controles ouve a extensão (`todos` são esses,
e sem nenhum volta `-32013`) e, num jogo com anticheat, só com a chave «Peso da mira» do jogo ligada. Com `ligada: false`, o ganho daquele controle é zero nas duas máscaras (os três eixos do giro que o pad
virtual recebe saem zerados, e o analógico e o cursor que o giro move ficam parados); o acelerômetro passa. O giro
volta com `ligada: true`, quando a seção Controles deixa de ouvir a extensão, quando a extensão sai da porta e no
«Parar tudo»; o jogo que fecha não o religa. O `vibracao.escala` (desde 14/11/2026) multiplica, de 0 a 1, a
força de tudo o que vai ao motor daquele controle, o jogo e as extensões, no funil único da força
(`forca_para` em `src/hefesto_dualsense4unix/daemon/ipc_rumble_policy.py`): nunca tira o pedido do jogo, só a
força; com mais de uma extensão vale a menor, e `1` devolve a força inteira. Ele sai junto com a extensão e no
«Parar tudo». Os dois valem por controle, de um a quatro, no cabo e no rádio; no Modo Nativo o jogo fala direto
com o controle e nenhum dos dois age.

O `corpo.ligar` (desde 16/11/2026) liga num controle o Som no corpo (o grave do som do jogo na vibração fina, com <!-- ref-externa: método da porta das extensões, não do daemon -->
`som_no_corpo` de 0 a 1) e o padrão dos motores no L2 e no R2 (`gatilhos: {tipo, forca}`, o `tipo` um dos padrões
dos motores: `tranco`, `batida`, `onda`, `coice`, `pancada_do_lado`, `ressoar` ou `ricochete`), pelo mesmo motor do
tato vivo que o perfil e a aba Jogar ligam. O pedido vale até `ate_ms` e se renova pedindo de novo antes do prazo; o
pedido sem nenhum dos dois solta aquele controle, e a extensão que sai da porta leva os próprios. O que o perfil liga segue
valendo: no corpo vale o mais forte, e nos motores fica o padrão do perfil, com a maior das duas forças. O `coice`
toca na soltura do gatilho e a `pancada_do_lado` com o estalo do som, como no perfil. Toca só com um jogo aberto; na
Bateria longa o corpo não toca e os motores descem à força da economia. No Modo Nativo e no Steam Input o jogo fala
direto com o controle: o pedido recusa (`-32011`, com `{canal: "corpo", modo}`), e o que já estava pedido cala ali.
No Nativo, o pedido inteiro (o `som_no_corpo` e o padrão dos `gatilhos`, que toca nos motores) vale onde a
Vibração daquele controle está com a extensão (22/12/2026), com o tipo e a força dela, nunca o padrão do perfil.
Vale por controle, de um a quatro, no cabo e no rádio. Com `som_no_corpo` pedido, a resposta diz o desfecho de agora
em `corpo`: `tocando`, ou `cedeu` com o `motivo` (`sem_aparelho`, `forca_zero`, `sem_endpoint`, `jogo_no_endpoint`,
`radio_cede`; o Pro e o 8BitDo respondem `sem_endpoint`). O toque de padrão registrado (`haptica.tocar`) honra a <!-- ref-externa: método da porta das extensões, não do daemon -->
mesma recusa: o rádio sem fatia livre cai no motor, o jogo no endpoint cai no nível de cada motor do tocador do
aparelho, que soma ao rumble do jogo e nunca o apaga, e a Força em 0 não cai em caminho nenhum. O jogo que manda a
háptica própria a um controle (um fluxo de quatro canais ou mais no nó de som dele) fica com ela (14/12/2026): ali o
`haptica.tocar` e o `vibracao.set` recusam (`-32011`, com `{vence: "jogo", canal, motivo: "haptica_do_jogo"}`), o que <!-- ref-externa: método da porta das extensões, não do daemon -->
já tocava ou vibrava cala, e o controle volta a aceitar quando o fluxo some; os outros controles seguem.

O `alto_falante.ligar` (desde 29/11/2026) pede, por controle e com prazo, a `fonte` do alto-falante dele (`jogo` é só o <!-- ref-externa: método da porta das extensões, não do daemon -->
som que o jogo manda àquele controle; `tudo` é o som inteiro do computador) e o `volume` (de 0 a 1). Vale até `ate_ms` e
se renova pedindo de novo; o pedido sem fonte nem volume solta o controle, e a extensão que sai leva os próprios. Ao
soltar, a fonte volta à que valia antes (a escolha da tela ou do perfil) e o volume ao que estava, salvo se a tela o
mexeu no meio: o que a tela mexeu fica. Entre extensões vale a fonte mais larga e o volume mais alto. No Modo Nativo e no
Steam Input o jogo fala direto com o controle: o pedido recusa (`-32011`, com `{canal: "som", modo}`). A resposta diz em
`alto_falante` `valendo`, ou `cedeu` com o `motivo` (`sem_aparelho`, `sem_endpoint`: o Pro e o 8BitDo não têm alto-falante
nosso). Vale de um a quatro controles, no cabo e no rádio, e o controle que sai e volta recebe o pedido de novo.

O `acessivel.ligar` (desde 03/12/2026) liga o Modo acessível: enquanto o pedido vale, o serviço move o cursor, clica e <!-- ref-externa: método da porta das extensões, não do daemon -->
aperta teclas num mouse e num teclado virtuais só do modo, e o controle virtual de cada jogador fica ligado e em
repouso, sem botão, eixo, gatilho, toque nem movimento (ver «O Modo acessível»).

Cada `aparelhos[]` é `{nome, tipo, estado, bateria, forca, id?, ligado?, controles?}`: `nome` (até 60 letras) é o único obrigatório, e um
texto solto vale `{nome}`; `tipo` é livre (até 30 letras); `estado` é `ligado` (o padrão), `procurando`,
`desligado` ou `falhou`; `bateria` vai de 0 a 100 e `forca` de 0 a 1, ou `null`; `id` (até 40 letras) é o alvo das ações do aparelho e `ligado` (verdadeiro ou falso) é a chave dele, os dois da extensão que gere os aparelhos, e `controles` são os que só aquele aparelho tem (ver «As ações, os aparelhos e o controle livre»). Cada `conexoes[]` é
`{id, tipo, transporte, estado, motivo}`: `id` (até 40 letras) e `tipo` (até 30) são da extensão, `transporte` é
`usb`, `bluetooth`, `rede` ou `local`, `estado` é o mesmo dos aparelhos e `motivo` (até 120 letras, ou `null`) diz
por que o aparelho não liga. Até 32 de cada. Um item torto recusa o estado inteiro (`-32003`, com a frase).
Desde 01/11/2026 a conexão pode levar `escolhas` (de 1 a 8 nomes, até 40 letras cada, sem repetir) e `escolha`
(um deles): os nomes que a extensão oferece para aquela conexão, como os adaptadores Bluetooth do computador, e o
que vale agora. Os dois vêm juntos, e a `escolha` fora das `escolhas` recusa o estado.
Desde 02/11/2026 o estado pode levar `linhas`, até 6 pares `{rotulo, valor}` (rótulo até 20 letras, valor até 40)
que o pedaço `linhas` do «Agora» mostra como estão, e `presentes`, até 32 nomes (até 40 letras cada) do que a
extensão tem agora, como as entradas da receita ativa, que o `aparece_com` lê pela chave `@presente`. A linha a mais
se corta; o texto longo, o par torto ou o nome vazio recusa o estado.
Desde 20/12/2026 o estado pode levar `trilhas`, `{jogo, memoria, universal}`, as três chaves e só elas, cada uma
`agindo`, `desligada` ou `em_espera`: qual parte da extensão age no jogo agora (`jogo`, o suporte próprio do jogo;
`memoria`, a leitura da memória do jogo; `universal`, o que a extensão faz em qualquer jogo). Fora da forma, recusa o
estado; sem `trilhas`, nada muda. A janela as lê pelo `mods.agora`: logo abaixo do topo, três selos (Jogo,
Memória e Universal) dizem cada um Agindo, Desligado (na Memória, Desligada) ou Em espera, e acende o que age, sem precedência do Hefesto
(dois `agindo`, dois acesos). Com `trilhas`, a faixa do alto deixa a `situacao` e os pares das `linhas`, que o
estado segue levando; a `frase` da `situacao` `calado` vai à dica do selo que age, que passa a Em espera. Quando
o jogo da janela não é o jogo em cena (ou a extensão não está ligada), nenhum selo age: o Jogo e a Memória dizem
a chave guardada (ligada, Em espera; desligada, Desligado ou Desligada) e o Universal, Em espera; na janela
que vale para todo jogo, o Jogo diz Em espera, porque a chave do jogo nativo nasce ligada em cada jogo.
Desde 16/11/2026 o estado pode levar `limiar`, de 0 a 10 na escala do `nivel`: a linha tracejada do pedaço
`clima`, onde a cena fica tensa. Fora da faixa, ou que não é número inteiro, recusa o estado.
Também desde 16/11/2026, a `situacao`, `{estado, frase}`, que a faixa do alto da janela mostra: `estado` é `tocando`,
`calado` ou `esperando`, e `frase` (até 120 letras, ou nula) é o jogo de agora ou o motivo do calado; e as `leituras`,
até 32 `{opcao, nivel, frase, cego}`, o que cada sentido lê agora, ao lado da opção `opcao` (o id de uma opção do manifesto, na forma de chave): `nivel` de 0 a 100 (ou
nulo, sem medidor), `frase` até 60 letras e `cego` verdadeiro no sentido que não lê nada. Estado fora da forma, nível
fora da faixa ou texto longo recusa o estado. O Hefesto de antes descarta os dois.
Desde 20/11/2026, a conexão pode levar o `estado` `esperando` (só a conexão, nunca o aparelho): a linha espera um
gesto de quem usa, como o aceite de uma página, e se pinta laranja, «Esperando o aceite», com o `motivo` na dica. E o
estado pode levar `acoes`, `{id da ação: texto}`, até 32: as ações `pedida` do manifesto que aparecem agora, e o
texto que vai ao lado de cada botão (vazio, nenhum). O texto vem de fora (o endereço de uma página, que pode ser a
palavra `null`), corta-se em 120 letras sem recusar o estado e se mostra como texto, nunca como marcação; o
`acoes` que não é objeto de textos recusa o estado. O Hefesto de antes descarta o `acoes` e recusa o estado com
`esperando`.
Desde 08/12/2026 o estado pode levar `maximos`, `{id da opção: número}`, até 32: o máximo de agora de um
`deslizante`, quando ele depende do computador. A janela usa o menor entre o declarado e o publicado, nunca abaixo
de `minimo + passo`; o valor guardado acima dele aparece no teto, sem se regravar. O id fora da forma de chave ou o
valor que não é número (o booleano também) recusa o estado. O Hefesto de antes descarta o campo.

Desde 26/12/2026 o estado pode levar `valores`, `{id da opção: valor}`, até 32: o valor que cada opção tem agora fora da
janela (no arquivo do jogo, por exemplo). Ele passa a ser a escolha guardada da opção, e a janela o mostra:

- **O que vale:** opção da própria extensão, do tipo `ligado`, `escolha`, `cor`, `deslizante` ou `numero`, menos a
  `chave`. O valor passa pela mesma conferência do gesto na janela (o `deslizante` se arredonda ao `passo`). O id
  desconhecido, o valor fora da faixa ou da lista e o par que se cruza caem sozinhos, sem recusar o estado; só o
  `valores` que não é objeto recusa.
- **Onde se guarda:** no valor próprio do jogo em cena, se ele tem um para aquela opção; senão, no padrão. O valor igual
  ao guardado não regrava nada.
- **A escolha da pessoa vem antes:** por 5 s depois de um gesto na janela, da troca do jogo em cena ou da abertura do
  processo, o Hefesto não troca o guardado. Passados os 5 s, vale o último `valores` publicado.
- **O que a extensão faz:** ao abrir, aplica o que leu em `HEFESTO_MOD_OPCOES` antes de publicar; a escolha que ainda
  não pôde aplicar (o jogo aberto, por exemplo) fica **fora** do `valores` até valer, senão a escolha se desfaz.
  Publicar sem o campo solta o que estava dito.

O Hefesto de antes descarta o campo.

`falhou` é só o que a pessoa tem de consertar: a permissão, o endereço que falta, o aparelho sem suporte, o serviço
que não abre. O aparelho, o adaptador ou o serviço que só não está ligado ao computador é `desligado`, com o `motivo`
dizendo o gesto («Ligue o adaptador USB do Pareado»). A aba Conexões não desenha a conexão `desligado`, e a janela da
extensão a mostra apagada, com o `motivo` na dica.

Quem só mostra o estado (a coluna «Agora» e a aba Conexões) pede `publicar:acessorios.estado`: o serviço guarda o
último para a janela e para a aba, e ele NÃO vai ao barramento, então os gestos do PS ficam os de sempre. Com
`ler:acessorios.gesto` o estado vai também ao barramento, e é ele que liga os gestos.

O estado tem dois canais (desde 05/12/2026). O canal de acessório é o da extensão que tem `aparelhos` ou
`ler:acessorios.gesto`: o `ligado` que falta vale `false`, e os `ajustes` são dele. O estado de toda extensão é o da
que não tem nenhuma das duas: manda só o que mostra (`linhas`, `situacao`, `leituras`) e o `ligado` que falta vale
`true`, porque quem fala está de pé. Em todo canal, o `ligado: false` dito apaga o que a janela lembra das escritas
da extensão e a mostra desligada. Até 04/12/2026 o `ligado` que faltava valia `false` em toda extensão, e a extensão
que só mostrava uma linha perdia na janela o que tinha escrito no controle.

Os tópicos de leitura são estes. `estado` é do controle do posto; `bateria`, `conexao`, `botoes`, `entradas`,
`movimento` e `luz` são de todo controle:

- `estado`: o estado do controle do posto (o do jogador 1) a cada tique;
- `botoes`: um botão apertado (`nome: "button.down"`) ou solto (`button.up`) em QUALQUER controle, de P1 a P4,
  cabo ou Bluetooth: `{botao, button, pressed, uniq, jogador}`. `botao` e `button` são o mesmo nome (`cross`,
  `r1`, `l2`, `dpad_up`…; `button` fica para quem lia a 2.1), `uniq` é o do controle, também no envelope, e `jogador`
  o número que ele acende agora (ou `null`). Cada borda sai uma vez, no tique em que acontece; o controle que
  sai solta o que segurava. Vale em todo modo, inclusive o Nativo, a pausa e a carência. O microfone chega como
  `mic_btn`. Até a 0.9.5.9 os dois gatilhos chegavam como `l2_btn` e `r2_btn`: quem aceita Hefesto mais velho que a
  0.9.6.0 lê os dois nomes;
- `entradas` (`nome: "controle.entradas"`): os analógicos, os gatilhos e o touchpad de QUALQUER controle, de P1 a
  P4, cabo ou Bluetooth: `{uniq, jogador, transporte, lx, ly, rx, ry, l2, r2, dedos}`. Os eixos e os gatilhos vão
  de 0 a 255 (o analógico solto é 128, o gatilho solto é 0); `transporte` é `usb` ou `bt`; `dedos` é a lista dos
  dedos no touchpad, `[{x, y}]` de 0 a 1 pela área dele, e `[]` quando nenhum encosta ou quando o touchpad não está
  sendo lido. Os dedos são o que o serviço já lê (a tela aberta, o cursor, o DSU): quem os quer sempre assina com
  `dedos: true` (só com `entradas`; outro valor é recusado), e o serviço mantém o touchpad de cada controle lido
  enquanto a conexão durar, sem tirá-lo do cursor do computador. Um controle sai só quando
  algo mudou além da faixa morta (2 num eixo, 0,01 num dedo; a ponta de um eixo sai sempre), no máximo 30 vezes por
  segundo, e o último valor sempre chega. O parado não sai; quem assina recebe o que já está fora do repouso, e o
  controle que sai manda o repouso uma vez. Vale em todo modo, inclusive o Nativo: a leitura só vê, nunca segura o
  controle nem o touchpad (quem tira o controle do jogo é o `acessivel.ligar`, com permissão própria); <!-- ref-externa: método da porta das extensões, não do daemon -->
- `movimento` (`ler:movimento`, `nome: "controle.movimento"`): o giroscópio e o acelerômetro de QUALQUER controle,
  de P1 a P4, cabo ou Bluetooth: `{uniq, jogador, transporte, giro: {x, y, z}, acel: {x, y, z}}`. `giro` é a
  velocidade angular em graus por segundo (duas casas) e `acel` a aceleração em g (três casas; parado, o módulo
  fica perto de 1, a gravidade), nas escalas do nó «Motion Sensors» do controle. É um tópico à parte das
  `entradas` de propósito: só enquanto alguém o assina o serviço mantém vivo o leitor de movimento de cada
  controle, sem o touchpad e sem tirar o giro do jogo. Um controle sai só quando um eixo andou além da faixa
  morta (2 °/s no giro, 0,02 g na aceleração, acima do tremor do controle parado), no máximo 30 vezes por
  segundo; quem assina recebe o de agora de cada controle, e o controle que sai manda uma vez o repouso, com giro
  e aceleração zerados (a aceleração zerada é «sem leitura», nunca um controle parado). Vale em todo modo,
  inclusive o Nativo e a pausa: a leitura só vê, nunca segura o controle;
- `bateria` (`nome: "battery.change"`): a carga de QUALQUER controle, de P1 a P4, cabo ou Bluetooth:
  `{uniq, jogador, transporte, pct, estado}`, com o `uniq` também no envelope. `pct` vai de 0 a 100; `estado` é
  `descarregando`, `carregando`, `cheio`, `fora_de_faixa`, `erro` ou `null` (o controle ainda não disse);
  `transporte` é `usb` ou `bt`. O controle cujo endereço o serviço não sabe sai com `uniq` e `jogador` nulos,
  também no envelope. Cada controle sai quando a carga anda 1 ponto ou a cada 5 s, e o que entra (ou volta)
  sai na primeira leitura; a mesa se relê no máximo uma vez por segundo. Até 04/12/2026 a carga era só o número do
  controle do posto;
- `conexao`: o controle que entra ou sai;
- `luz` (`ler:luz`, `nome: "controle.luz"`, desde 05/12/2026): a cor que a barra de luz de QUALQUER controle mostra
  agora, de P1 a P4, cabo ou Bluetooth: `{uniq, jogador, rgb}`, com `rgb` de 0 a 255 e a barra apagada em
  `[0, 0, 0]`. É a mesma cor que a tela mostra no cartão do controle (o perfil, a escolha da aba, a escrita de uma
  extensão e a luz do Modo Nativo, quando o serviço a vê); a cor que o serviço não sabe não sai, nunca inventada.
  Cada controle sai quando a cor muda, no máximo 30 vezes por segundo (a cor se relê a cada 0,1 s, só enquanto
  alguém assina), e quem assina recebe logo a de agora de cada controle visto.

Os demais são do jogo e do perfil, e cada um é uma permissão à parte:

- `jogo.vibracao` (`ler:jogo.vibracao`) entrega duas notificações. `nome: "jogo.vibracao"` é a vibração que o
  jogo pede a UM controle, de qualquer jogador (P1 a P4), com o `uniq` dele no envelope:
  `{uniq, jogador, pedido: [fraco, forte], efetivo: [fraco, forte], jogo: [esq, dir], t}`.
  `pedido` é o que o jogo mandou; `efetivo` é o que chegou aos motores (`[0, 0]` quando o par fixado pela tela
  vence ou a escrita foi recusada), e a batida segue o `efetivo`. `jogo` diz o `efetivo` por lado do controle
  (`esq` é o motor forte, `dir` o fraco; `pedido` e `efetivo` ficam na ordem `[fraco, forte]`); o campo `toques`,
  que vinha da seção dos meus toques, saiu junto com a seção.
  `jogador` é o número que o controle acende agora (ou `null`); `t` é
  o `time.monotonic()` do serviço. Enquanto o `efetivo` não for zero o evento se repete a cada 250 ms, mesmo
  sem valor novo: quem acompanha para o aparelho dele quando a batida some. O teto é de 60 por segundo por
  controle; o que o teto atrasa sai no tique seguinte, e o último valor, sobretudo o zero, sempre chega.
  `nome: "jogo.fechou"` (`{appid, t}`) diz que o jogo em cena saiu; quem vibrava recebe antes o zero que
  faltava. A batida roda no tique do gamepad virtual do P1, e `jogo.fechou` sai do tique do autoswitch (só com
  ele ligado): no Modo Nativo o Hefesto não vê a vibração;
- `perfil.jogo` (`ler:perfil.jogo`) entrega `nome: "perfil.trocou"`: `{perfil, perfil_de_antes, jogo, em_cena, estilo,
  controles: [...], memoria, t}`, em que `perfil_de_antes` é o nome do perfil que saiu na última troca de perfil (`null`
  até a primeira troca, desde 14/12/2026), em que `jogo` é a chave do jogo em cena (`steam_app_<N>`; sem appid, `jogo:<id da extensão>:<chave>`,
  a do jogo cujo perfil próprio venceu na janela em foco, desde 08/12/2026, ou, com o jogo em cena e desde 15/12/2026,
  a do jogo cuja `janela` casa a janela em foco, declarada pelo leitor ou pelo `lancador.jogos` de uma extensão
  ligada, qualquer que seja o nome do perfil; `null` fora de jogo e no jogo sem appid que nem perfil nem janela
  nomeiam),
  `em_cena` diz se há jogo aberto, com appid ou sem (o jogo nativo do Linux, fora da Steam, também: é a mesma
  pergunta que decide o modo do controle), `perfil` o nome do perfil efetivo e `estilo` a chave do estilo dele (ou
  `null`). `controles` tem um item por controle, `{jogador, perfil, jogo, em_cena, estilo}`, com o número que o
  controle acende (ou `null`): a extensão segue o controle cujo `jogo` está na lista que a pessoa escolheu. Sai a
  cada troca de perfil, de jogo (o sem appid também, ao abrir e ao fechar) ou de estilo (no arquivo do perfil), e
  quando um controle entra ou sai; quando o jogo com appid fecha, sai depois do `jogo.fechou`.
  `memoria` (desde 02/11/2026) diz se a chave «Memória» do jogo em cena está ligada, pelo mesmo arquivo que o
  leitor lê ao abrir o jogo (`false` fora de jogo), e sai de novo quando a chave muda;
  É estado, não evento: o serviço guarda o último, e quem assina depois recebe o de agora logo na assinatura.
  O `estilo` é a chave da lista de estilos de jogo, a do estilo trazido por extensão inclusive, e o envelope leva o
  `uniq` do posto;
- `jogo.gatilho` (`ler:jogo.gatilho`) entrega `nome: "jogo.gatilho"`: o efeito que o jogo escreveu no gatilho de
  UM controle, de P1 a P4, `{uniq, jogador, lado, modo, forca, posicao, t}`. `lado` é `esquerdo` ou `direito`;
  `modo` é `desligado`, `resistencia`, `arco`, `galope`, `arma`, `vibracao`, `metralhadora` ou `outro`; `forca`
  vai de 0 a 1 (o galope diz 1, porque o bloco dele carrega pés e frequência) e `posicao` é onde o efeito começa
  no curso, de 0 a 1. Sai uma vez por mudança de bloco, no máximo 50 por segundo por lado; o que o teto atrasa
  sai no tique seguinte e o último valor sempre chega. Quando o pad sai ou o jogo fecha, quem tinha efeito
  recebe `desligado`. Vale para cabo e Bluetooth;
- `jogo.haptica` (`ler:jogo.haptica`) entrega `nome: "jogo.haptica"`: o envelope da háptica por áudio de UM
  controle, `{uniq, jogador, intensidade: [esquerdo, direito], t}`, cada lado de 0 a 1 (o RMS dos canais 3 e 4;
  senoide de fundo de escala vale 1), em passos de 0,02, de 20 em 20 ms, no máximo 50 por segundo por controle e
  só quando o nível muda. Enquanto não for zero o evento se repete a cada 250 ms. Sem som por meio segundo, com
  a fonte seca ou com o jogo fechado, o zero sai. No cabo e no Bluetooth é só o que o jogo mandou: o nó em que
  o jogo toca é o mesmo em que o Hefesto toca a própria mistura (o rumble convertido, os lados dos gatilhos, o
  Som no corpo e o toque das extensões), e o envelope desconta, por motor e em potência, o que o Hefesto
  escreveu nos últimos 300 ms (no cabo, com o ganho que o laço põe nos motores antes da placa); o que o Hefesto
  e as extensões tocam sozinhos publica zero, e só o que passa de um quarto da potência própria conta como jogo. O resto segue: depois do ganho da háptica dele, e zero quando
  a vibração não vai a ele. Não há segundo gravador: o envelope lê o PCM que a ponte do rádio e o ouvido da
  placa já leem;
- `jogo.acessorio` (`ler:jogo.acessorio`) entrega `nome: "jogo.acessorio"`: o que o jogo pede a um acessório,
  passado por outra extensão, `{funcoes: {<função>: 0 a 1}, origem, t}`. O nome de cada função é das extensões que
  conversam (minúsculas, algarismos e `_`, até 32 letras, começando por letra; até 16 por extensão); o Hefesto não
  sabe que acessório é nem o que cada função faz, e quem assina traduz cada uma para o aparelho dele. `origem` é o
  `id` da extensão que publicou (o serviço o põe; o que a extensão mandar em `origem` ou `t` cai) e `t` é o
  `time.monotonic()` do serviço. Quem publica nunca recebe o próprio evento. Quando a extensão que publicou sai
  (parada, morta ou desligada) com alguma função acima de zero, o serviço publica em nome da extensão um
  `jogo.acessorio` com cada função que o usuário usou em 0, e quem assina nunca fica com a última força presa. Só existe
  publicado por extensão: o serviço não o origina;
- `acessorios.gesto` (`ler:acessorios.gesto`) entrega `nome: "acessorios.gesto"`: o gesto do PS que comanda os
  acessórios, `{uniq, jogador, gesto, valor}`. `gesto` é `sobe`, `desce`, `para`, `perfil_seguinte`,
  `perfil_anterior`, `nivel_ao_vivo` (`valor` de 0 a 1), `surto` ou `camada` (`valor` 1 liga, 0 desliga); nunca um
  botão cru. O «Parar tudo» da janela chega como `para` com `uniq` e `jogador` nulos e `mod`, o `id` da
  extensão a que se destina; só a extensão o recebe. A extensão sem `ler:acessorios.gesto` o recebe como
  `extensao.parar` (`topico` e `nome`), `{mod}`, sem assinar nada, e o prazo dos 300 ms abaixo vale igual. Só existe com a modificação ligada e com aparelho: a modificação devolve o próprio estado por
  `acessorios.estado`, o Hefesto guarda o último e, sem ele (ou sem aparelho, ou quando a conexão cai), PS + R2 é o
  que sempre foi. Enquanto o gesto vale, o R2, o L2, o R1, o L1 e o direcional que o comandam não chegam ao
  jogo, por controle. `ajustes` é do canal de acessório e aceita `limiar_fundo` (50 a 100 %), `acelerador`, `camada`, `camada_s`,
  `lado_unico`, `gestos_no_nativo`, `toque_de_confirmacao`, `pulso_da_barra` e `sem_pisca`; o resto cai. Um `para` sem o `ligado: false` de
  volta em 300 ms faz o serviço encerrar a modificação pelo PID (SIGTERM, depois SIGKILL).

- `jogo.som` (`ler:jogo.som`) entrega `nome: "jogo.som"`: um estalo do som do jogo,
  `{t, evento: "estalo", lado, energia, canais, bandas}`. `lado` vai de -1 (todo à esquerda) a 1 (todo à direita),
  `energia` de 0 a 1, `canais` é 2 e `bandas` são 24 números log-mel (dB, dos graves aos agudos) dos primeiros ~21 ms
  do estalo: dois estalos de timbres diferentes dão bandas distantes, o mesmo timbre repetido dá bandas próximas.
  Só o derivado cruza a porta, nunca amostra de áudio. O som do jogo é um só para todos os controles, e o
  envelope não leva `uniq`. O ouvido do jogo grava o fluxo do jogo em cena enquanto houver assinante, mesmo com o
  tato vivo sem pedir o som; sem jogo, nada sai;
- `microfone.nivel` (`ler:microfone.nivel`) entrega `nome: "microfone.nivel"`: `{uniq, nivel, mudo, do_jogo, t}`
  de cada controle, quatro vezes por segundo. `nivel` é o pico de 0 a 1 do último quarto de segundo, `mudo` diz se o
  microfone está mudo (então `nivel` é 0) e `do_jogo` se o jogo em cena captura a fonte daquele controle (`null`
  quando não dá para saber). O medidor só abre o microfone enquanto houver assinante, no cabo e no rádio, e nenhum
  nível vai para arquivo;
- `jogo.identidade` (`ler:jogo.identidade`) entrega `nome: "jogo.identidade"`:
  `{chave, executavel, buildid, loja, emulador}`. `chave` é a mesma do `perfil.jogo` (`steam_app_<N>`,
  `jogo:<id>:<chave>` ou `null` fora de jogo), `executavel` o nome do arquivo do jogo (ou `null`; sem appid, o da
  janela em foco), `buildid` o da versão instalada, lido do `appmanifest_<N>.acf` (ou `null`), `loja` é `steam` ou o
  id da extensão que entrega o jogo, e `emulador` o nome do emulador quando o jogo roda num (ou `null`). Nunca leva PID. É estado: quem assina depois recebe o de agora logo na assinatura.
  O jogo da Steam por que a escada de rotas do Proton já passou leva também `dualsense_nativo` e `rota_do_proton`
  (`[{transporte, degrau, estado}]`). O `dualsense_nativo` é `confirmado` (uma rota acendeu o gatilho ou a háptica
  do jogo), `procurando` (a escada ainda sobe), `sem_rota` (nenhum degrau acendeu) ou `desligado` (a chave do jogo
  nativo daquele jogo está desligada: o jogo abre sem a variável da rota e a escada não sobe). Sem escada nem chave
  desligada, os dois campos não vêm.
- `jogo.estilo` (`ler:jogo.estilo`, desde 14/11/2026) entrega `nome: "jogo.estilo"`: `{estilo, jogo, controles:
  [{jogador, estilo}], t}`, em que `estilo` é a chave do catálogo dos estilos
  (`src/hefesto_dualsense4unix/profiles/estilos_de_jogo.py`, como `terror`, `fps`, `corrida`, `luta`) do perfil
  que vale, ou `null` (sem estilo, fora do catálogo, ou sem jogo aberto: desde 16/11/2026 o estilo do perfil só
  vale com o jogo em cena, pelo `em_cena` do `perfil.trocou`, o do serviço para `estilo` e o de cada controle para o <!-- ref-externa: tópico do barramento, não método do daemon -->
  dele; o jogo nativo sem appid também está em cena, e o perfil do jogo que fechou não deixa o estilo dele), e
  `jogo` a mesma chave do `perfil.jogo` (`null` no jogo sem appid, com o estilo dele). Sai do
  `perfil.trocou` só quando o estilo, o jogo ou o estilo de um controle muda: ao abrir e ao trocar de jogo. É <!-- ref-externa: tópico do barramento, não método do daemon -->
  estado: quem assina depois recebe o de agora logo na assinatura.
- `sistema.som` (`ler:sistema.som`, ensaio) entrega `nome: "sistema.som"`: `{t, nivel}`, o volume do som que toca
  na saída padrão do computador, com `nivel` de 0 a 1 (o pico da janela, nunca o áudio). Ao contrário do
  `jogo.som`, não pede jogo em cena: é o som do computador inteiro. Quem assina deve tomar por silêncio o que
  ficar mais de 1,5 s sem evento. Quem o publica é o medidor do serviço (seção «O som do computador»): abre a
  captura só com assinante, publica a cada 125 ms, publica zero quando não há saída padrão ou o servidor de som
  está em recuo, e nunca leva áudio; nenhum nível vai a arquivo;
- `modo.aba` (`ler:modo.aba`) entrega `nome: "modo.aba"`: `{uniq, jogador, secoes: {controles, gatilhos, luz,
  vibracao}}`, um por controle, só quando muda. Cada seção diz o modo que vale ali no perfil ativo:
  `automatico`, `personalizado` ou `extensao:<id>`; o controle que escreve o seu por cima leva o dele. O modo de
  uma extensão que não está viva sai como `personalizado`. É estado: quem assina depois recebe o de cada controle
  logo na assinatura.
- `jogo.memoria` (`ler:jogo.memoria`, ensaio) é o nome dos valores que a receita declara, lidos da memória do jogo:
  `{<nome>: valor, t}`. Quem lê é o leitor (`integrations/leitor_do_estado.py`), pai do jogo, por
  `process_vm_readv`; a extensão nunca recebe acesso ao processo. A receita declara de 1 a 64 linhas
  `{nome, modulo, cadeia_de_ponteiros (1 a 8), tipo (i8 a u64, f32, f64), hz (até 30)}`, ou a linha de ponte
  `{nome, ponte, hz}`: o valor `ponte` vem da caixa postal HP1 que um mod de dentro do jogo (o HefestoPonte, no
  UE4SS) escreve no `%TEMP%` do prefixo do Proton (`hefesto-ponte-<appid>.txt`), lida pelo mesmo leitor, sem
  entrar no processo do jogo; a linha de ponte não leva `modulo` nem cadeia, e o valor sai `null` quando a caixa
  falta, quando o número dela para por 1,5 s ou quando o registro já estava lá antes do jogo abrir. Nada se lê,
  nem a caixa, sem a chave «Memória» daquele jogo ligada, que nasce desligada e só a janela grava; num jogo com
  anticheat conhecido (`integrations/anticheat_conhecido.json`), ligar a chave pede o aviso visto antes. Com o
  `buildid` fora da faixa `{min, max}` da receita, nada se lê. O caçador (`Varredura`) devolve só
  `{token, contagem}`, e o endereço sai quando sobra um candidato; acima de 1 000 000 de candidatos guardados,
  recusa e pede um valor menos comum.
  O `hefesto-launch.sh` põe o leitor na frente do jogo (`por_o_leitor_na_frente`) só quando a chave daquele jogo
  está gravada; o leitor confere a chave de novo e, desligada, abre o jogo direto, sem ficar de pai. Ligado, ele
  atende a porta em `$XDG_RUNTIME_DIR/hefesto-dualsense4unix/leitor-do-estado.sock` (0600) e some com o jogo. A
  assinatura leva as linhas: `eventos.assinar` com `topicos: ["jogo.memoria"]` e
  `memoria: {entradas: [...], faixa: {min, max}}`; sem as linhas, ou fora da forma, recusa. Sem jogo com o leitor, nada
  chega, e a porta tenta de novo a cada segundo. A chave desligada no meio do jogo para a leitura no pedido seguinte.
  O caçador fala por `memoria.varrer` (`tipo`, `valor` e, opcional, `modulo`: só a imagem daquele executável,
  da base ao `SizeOfImage` do cabeçalho PE, que acha uma variável global como o GWorld) e `memoria.refinar`
  (`token`, `comparacao`, `valor`), com a mesma permissão; voltam `{token, contagem}`, e o `endereco` quando sobra
  um.
- `jogo.tela` (`ler:jogo.tela`, ensaio) entrega `nome: "jogo.tela"`: `{t, dano, flash, escuro, tremor, saturacao}`,
  cada um de 0 a 1, até 5 vezes por segundo, o teto que custa 1% de um núcleo (`integrations/tela_do_jogo.py`).
  Cada quadro do portal de captura vira uma grade de 32 por 18 cores médias. `dano` é o vermelho que sobe nas bordas, `flash` o brilho que salta, `escuro`
  o quanto falta de luz, `tremor` o deslocamento da cena inteira e `saturacao` a cor viva. Com regiões declaradas
  pela receita (até 8, `{nome, x, y, largura, altura, cor, tolerancia}`, em frações da tela; medida que não é
  número, ou que sai da tela, recusa a receita), vem também `regioes: {nome: fração}`. Nenhum pixel cruza a porta.
  O portal abre só com o `tela.ver`, que a extensão manda no clique de «Ver a tela», para quem assina `jogo.tela`;
  assinar sem ele não abre nada. A captura é uma só para a máquina, o evento chega a todo assinante, e a captura fecha no
  `tela.parar`, quando o jogo fecha e quando a extensão sai. Sem portal, ou com ele caído, os cinco chegam `null` uma vez (ausente, nunca
  zero) e a captura tenta de novo sozinha. A fonte é o portal `ScreenCast` pelo PipeWire (o `pipewiresrc` do
  GStreamer): o primeiro `tela.ver` pede ao sistema a escolha da tela, e a ficha que volta reabre sem pedir de novo; a
  escolha cancelada apaga o pedido, e só o `tela.ver` seguinte pergunta de novo. As
  regiões vão na assinatura: `eventos.assinar` com `topicos: ["jogo.tela"]` e `tela: {regioes: [...]}`.

`jogo.momento`, `sistema.app_abriu` e `sistema.hora` são nomes reservados: nenhum existe como permissão nem tem
fonte, e uma modificação que peça um deles é recusada como qualquer permissão desconhecida.

As escritas valem para qualquer controle, de P1 a P4, pelo `uniq` dele.

Cada evento chega como notificação, sem `id`:

```json
{"jsonrpc": "2.0", "method": "evento",
 "params": {"topico": "estado", "nome": "state.update", "uniq": "<uniq>", "dados": {}}}
```

`eventos.desassinar` larga cada tópico da lista sem fechar a conexão: as filas dele saem, o encaminhamento e o
aviso das quedas param, e nada dele chega depois da resposta. Quem larga as `entradas` larga também os `dedos`;
para seguir com as quedas sem os dedos, assina de novo sem `dedos`. Sem nenhuma extensão no `movimento` (ou nos
`dedos`), o tique deixa de pedir o leitor de cada controle e ele fecha no prazo da demanda, 5 s; a extensão que
segue assinada continua recebendo. Um tópico da lista que esta conexão não assinou recusa o pedido inteiro
(`-32003`), sem largar nenhum.

O serviço guarda até 256 eventos por assinatura. Quando a fila enche, o mais antigo sai: quem lê devagar
perde eventos velhos, e o tique do serviço nunca espera. Em `botoes`, o aperto e a soltura andam numa fila só,
na ordem do tique, e a fila cheia tira juntas as duas bordas seguidas mais antigas de um mesmo botão: quem lê
devagar perde toques velhos, nunca a última borda de um botão.

## O Modo acessível

Com a permissão `pedir:acessivel` (desde 03/12/2026), a extensão pede `acessivel.ligar` e o serviço vira o controle em <!-- ref-externa: método da porta das extensões, não do daemon -->
mouse e teclado para quem joga no Modo acessível. O modo é um para todos os controles, de um a quatro, no cabo e no
rádio: o pedido não leva `uniq`, e o controle que sai e volta, na mesma porta ou em outra, entra no modo ao voltar.
Cada chamada traz o estado inteiro e troca o anterior da mesma extensão; renovar é chamar de novo. Uma extensão por
vez.

| campo | tipo e faixa | obrigatório | o que é |
| --- | --- | --- | --- |
| `mao` | `"direita"`, `"esquerda"` ou `"desligada"` | sim | a mão que joga; `desligada` solta e desliga, e os outros campos nem são lidos |
| `ate_ms` | inteiro de 1 a 2000 | sim, com mão | o prazo; sem renovar dentro dele o serviço solta e desliga sozinho |
| `cursor` | `{velocidade?}`, inteiro de 1 a 12 | não | sem o campo vale a velocidade do cursor da Navegação, a de agora (desde 04/12/2026) |
| `rolagem` | `{segurando?, velocidade?}`: verdadeiro ou falso, inteiro de 1 a 5 | não | `segurando` liga o acorde de rolar (R1 + R2 na direita); sem `velocidade` vale a da Navegação (desde 04/12/2026) |
| `botoes` | `{<botão>: <ação>}`, até 20 pares | não | o que cada botão faz; o botão fora do mapa não faz nada |
| `auto_clique` | `{acao?, inicio_cps, teto_cps, ate_o_teto_ms, acelera?, curso_ate_o_teto?, ativar?}` | não | o botão do auto-clique clica sem parar; sem o campo, ninguém auto-clica |

O analógico da mão move o cursor (o direito na direita, o esquerdo na esquerda), e o outro não faz nada. Desde
04/12/2026 todo controle move o mesmo cursor, rola e clica: o analógico da mão de cada um soma no mesmo cursor, e o
auto-clique de dois controles bate num relógio só, no maior ritmo pedido, sem passar do `cps_maximo`. O que a janela
Acessibilidade e a aba Navegação gravam (o filtro e o modo do botão, o ajuste do cursor e as velocidades que o pedido
omite) vale no tique seguinte, sem pedido novo; o gatilho do auto-clique e as peças do acorde seguem o pedido, não o
modo do botão (a tabela é `FONTE_DO_MOTOR` em `core/acessivel.py`). Os nomes
dos botões do pedido são os da mão direita: com `mao: "esquerda"` o serviço reflete cada nome pelo eixo do meio do
controle, o de fora de um lado pelo de fora do outro (`triangle` e `dpad_up`, `cross` e `dpad_down`, `circle` e
`dpad_left`, `square` e `dpad_right`, `r1` e `l1`, `r2` e `l2`, `r3` e `l3`, `options` e `create`,
`touchpad_right_press` e `touchpad_left_press`; `touchpad_middle_press` e `ps` ficam). O mapa aceita todo botão
menos `ps` e os dois analógicos; o `r2` só fica de fora com `auto_clique` sem `__AUTO_CLIQUE__` no mapa, porque aí o
gatilho da mão é dele.

As ações são uma lista fechada, a mesma da tela dos botões: `BTN_LEFT`, `BTN_RIGHT`, `BTN_MIDDLE`, as teclas e
combinações do grupo «Função do teclado» que são só `KEY_*`, o teclado na tela (`__TOGGLE_OSK__`) e `__NADA__`.
Desde 08/12/2026, entra também toda `KEY_*` sozinha que o teclado virtual emite (a tecla gravada pelo «Outra tecla…»
da janela), sem combinação nova. Abrir programa, a Steam e os tokens de analógico ficam de fora. Desde 04/12/2026 entram três ações do modo:
`__ALTERNAR_ROLAGEM__` (cada toque troca o analógico da mão entre o cursor e a rolagem; segurar não repete),
`__PRENDER_CLIQUE__` (um toque segura o botão esquerdo, o outro solta, para arrastar) e `__AUTO_CLIQUE__` (o botão leva
o auto-clique, num botão só e com o grupo `auto_clique`; sem essa ação, o auto-clique é do gatilho da mão).

No `auto_clique`, `acao` é uma ação da lista (o padrão é `BTN_LEFT`), `inicio_cps` vai de 1 ao `teto_cps`, `teto_cps`
de 1 a 1000 e `ate_o_teto_ms` de 0 a 60000. O gatilho aperta a partir de 30 de 255 e solta abaixo de 15. O primeiro
clique sai no aperto; o ritmo sobe em linha reta do início ao teto pelo tempo segurado e fica no teto; soltar zera a
rampa. Cada clique fica apertado por meio período, até 60 ms. O serviço entrega até o `cps_maximo`, a metade dos
tiques do laço por segundo (30 de fábrica): pedir mais não é erro, e a resposta diz quanto vale.

Desde 04/12/2026: `acelera` é `"tempo"` (o padrão, a rampa acima) ou `"forca"`, em que o ritmo segue o curso do
gatilho a cada tique, do limiar (30) até `curso_ate_o_teto` (31 a 255, de fábrica 255); num botão sem curso a força
vale o tempo. `ativar` é `"segurando"` (o padrão) ou `"alternando"`: um aperto liga, o dedo solto mantém os cliques e
o aperto seguinte desliga; alternando só existe pelo tempo, e `"forca"` com `"alternando"` recusa (gatilho solto não
tem força). Com `rolagem.segurando`, a peça do acorde que chega espera a outra por 80 ms: o primeiro clique do
gatilho sozinho sai no tique em que a janela vence, e o toque mais curto que a janela sai como um clique só (o R1 idem,
uma vez). Formado o acorde, o analógico rola, o gatilho não clica e o R1 não age até a peça soltar, em qualquer ordem
de chegada e de saída. A rolagem alternada é de todos: o toque de qualquer controle alterna. O acorde inverte a
função só do analógico de quem o segura, enquanto dura (no cursor, rola; com a rolagem alternada, devolve o cursor):
um controle rola enquanto outro move, no mesmo tique. O modo sempre nasce no cursor.

A resposta é `{status, mao, cps_maximo, valendo, estado}`. O `valendo` traz o `ate_ms`, o `cursor` (`analogico` e
`velocidade`), a `rolagem` (as peças físicas do acorde e a `velocidade`, quando pedida), os `botoes` com os nomes
**físicos**, depois do reflexo, e o `auto_clique` com o `botao` físico, os ritmos já limitados pelo `cps_maximo`, o
`acelera`, o `curso_ate_o_teto` e o `ativar`. O `estado` é o do último tique: `analogico` (`cursor` ou `rolagem`) e
`controles`, um `{uniq, ligado, travado, cps, clique_preso}` por controle, com o apelido no `uniq`. O estado completo
do serviço publica o mesmo, pela mesma função, no `acessibilidade.acessivel` de cada controle (o `valendo` e o item de
`estado` daquele controle); sem pedido que vale, a chave não existe. Com `mao: "desligada"` a resposta é `{status, mao, cps_maximo, atende}`:
serve para ler o teto sem ligar nada, e `atende` diz se o serviço ligaria agora; quando não, `modo` diz o modo que
impede (`nativo` ou `steam_input`).

O campo fora da faixa ou da lista recusa o pedido inteiro com `-32003` e a frase que diz o campo; campo que o
contrato não tem também recusa, e o pedido leva só a configuração (curso, ritmo de agora ou clique recusam). No Modo Nativo e no Steam Input o jogo fala direto com o controle e não há o que
calar: `-32011` com `{canal: "acessivel", modo}`, e o modo que valia cai. Com outra extensão no modo: `-32011` com
`{canal: "acessivel", vence: "extensao:<id>"}`. Sem o mouse e o teclado virtuais: `-32013`.

Tudo o que o modo segurava se solta, o mouse e o teclado do modo fecham e o controle volta ao jogo com o aperto de
agora quando: a extensão pede `desligada`; o prazo vence; a conexão cai; a chave desliga ou o «Parar tudo» corre; o
Modo Nativo ou o Steam Input liga; o serviço pausa ou para. O pedido novo que troca a mão, o mapa, o `ativar` ou o
acorde solta antes o que o anterior segurava. O controle que sai solta o que só ele segurava (o auto-clique travado
e o clique preso dele), e os outros seguem; o segundo aperto solta o auto-clique alternado. A tabela das causas é
`CAUSAS_DA_SOLTURA` em `core/acessivel.py`. Enquanto o modo vale, a tabela de botões do perfil, o cursor e o teclado da Navegação e o
servidor de movimento (DSU) ficam calados; a vibração e os gatilhos que o jogo manda seguem chegando ao controle.

## Uma extensão publica para as outras

O `eventos.publicar` `{topico, dados}` passa um evento de uma extensão a todas as que têm `ler:<tópico>`, pela
mesma fila de 256 por assinatura. Só vale para a lista fechada de tópicos publicáveis, que hoje é um,
`jogo.acessorio`, e pede `publicar:jogo.acessorio` no manifesto (a frase vai na dica da chave armada e no «Ver permissões» do ⋮ antes do «sim»). Em
`dados` vai só `funcoes`; o serviço monta o envelope com `origem` e `t`. As recusas:

- sem a permissão: `-32010`;
- tópico fora da lista, `dados.funcoes` ausente, vazio ou que não seja objeto, nome de função fora da
  regra, mais de 16 funções da mesma extensão ou valor fora de 0 a 1: `-32003`, com a frase;
- mais de 20 publicações aceitas por segundo da mesma extensão: `-32003`; a janela é de 1 s, e a recusada não
  conta.

Um tópico publicável novo só entra quando uma segunda conversa real entre extensões o pede, nunca por adiantado
(05/12/2026). O pedido diz quem publica, quem lê e a forma de `dados`; a mudança acrescenta a linha em
`TOPICOS_DE_PUBLICACAO` (`mods/manifesto.py`), o tópico do barramento, a frase da permissão e a seção do tópico neste
contrato, com o teste do envelope. A lista segue fechada: a extensão não abre tópico por conta própria.

## A vibração de um controle

A extensão que acompanha o jogo lê `jogo.vibracao` (a vibração de cada controle, acima) e a que faz um controle
vibrar pede `vibracao.set {uniq, fraco, forte}`: o serviço aplica pelo `rumble.set`, com o teto e a força de
cada controle, e em cada motor sai o pedido mais forte (ver «O teto e o mais forte»). Os dois nomes não dizem que
aparelho está do outro lado. Quando a conexão cai (parada, morta ou desligada), os pedidos vivos da extensão saem
e cada controle que o último `vibracao.set` da extensão deixou acima de zero recebe `fraco: 0, forte: 0`, menos aquele
em que o jogo ou outra extensão ainda vibra: nenhum motor fica preso.

O par de um `vibracao.set` vale por 3 s
(`TETO_DO_RUMBLE_FIXADO_S` em `src/hefesto_dualsense4unix/daemon/subsystems/rumble.py`): sem um novo pedido
nesse prazo, o serviço o solta (`reassert_rumble`, no mesmo arquivo). Quem quer uma
vibração contínua repete o pedido antes dos 3 s. A resposta de sucesso não garante o motor: no Modo Nativo, e com o `uniq` de um controle fora da
mesa, a resposta traz `status: "recusado"`, o `desfecho` e o `motivo` na frase
(`RUMBLE_RECUSADO_MODO_NATIVO` e `RUMBLE_RECUSADO_ALVO_AUSENTE`, em
`src/hefesto_dualsense4unix/daemon/subsystems/rumble.py`). Quem acompanha o
resultado lê o `status`.

Quem faz CADA controle vibrar (não só o do posto) pede `controles.lista`: os controles ligados agora, cada um
uma vez, com o `jogador` que ele acende (ou `null`) e, desde 02/11/2026, a `cor`: o nome do plástico que a
interface mostra (o que se deu ao controle, senão o de fábrica), só quando o serviço o sabe. Desde 29/11/2026, o
`transporte` de cada controle, `usb` ou `bt`, nulo quando o serviço não o sabe: a extensão que mostra a conexão de
cada controle a diz por ele, e cada controle diz o seu, cabo e rádio na mesma lista. Desde 05/12/2026, os números
do plástico, só quando o serviço sabe o plástico: `luz`, `[r, g, b]`, a cor que a barra acende «na cor do
plástico» (a mesma da aba Iluminação; o plástico escuro e neutro fica sem a `luz`), e `tom`, `#rrggbb`, a cor da borda
do controle nas telas, já legível no fundo escuro; e o `modelo` (`dualsense`), que o `arte.controle` recebe. As duas
cores saem da tabela dos plásticos do Hefesto: a extensão não leva cópia da tabela, e o modelo novo chega sem mudar a
extensão. Desde 21/12/2026, a `luz_forte_do_jogador`, `#rrggbb`: a cor que o serviço acende naquele controle (a do
jogador, a escolhida na aba Iluminação ou a do plástico, sem a camada das extensões nem a do jogo), mais forte (o mesmo
matiz na luz 0,65 e na saturação cheia; o cinza vira branco); sem a cor lida, a do número do jogador. É a cor que a
`cor` de `padrao` `jogador` acende. A extensão relê a lista a cada conexão e a cada minuto, então a cor trocada na
tela chega a ela em até um minuto. Sem a lista do serviço, vale o controle do posto; a lista que falha volta vazia.

O `arte.controle {modelo?}` (`ler:conexao`, desde 05/12/2026) entrega o desenho do controle do Mapa, só para ler:
`svg`, o mesmo arquivo que a tela desenha (a extensão nunca leva cópia), `pecas`, `{botão: id do grupo no svg}`
com os nomes do tópico `botoes` (`cross`, `l2`, `dpad_up`, `create`, `mic_btn`, `touchpad_left_press`…), e `barra`, o grupo da
barra de luz. Sem `modelo` vale `dualsense`; o modelo que o Hefesto não desenha recusa com `-32003`. O desenho tem
uns 100 KB: a extensão o pede uma vez por modelo e o guarda. O método entrou na versão 2 da porta sem mudar a faixa: quem pede `>=2,<3` e não o usa
não muda nada. O servidor de aparelhos do próprio DualSense mora na extensão `pareado`, que usa este método e o `vibracao.set`.

## Os modos do gatilho

O `modo` do `gatilho.set` é um destes nomes, e os `params` são uma lista de inteiros na ordem da tabela. O que sai
da lista, da contagem ou da faixa recusa o pedido com `-32003` e a frase. Nos modos com início e fim, o fim vem
depois do início. O `MultiPositionVibration` com frequência 0 e alguma força acima de zero recusa (o controle o lê
como desligado). O `Custom` recusa os modos de depuração do firmware (`0xFC`, `0xFD` e `0xFE`). Só os dois modos
por posição aceitam a lista aninhada: 10 sublistas (vale o primeiro de cada), 5 de 2 ou 2 de 5; no
`MultiPositionVibration` aninhado, a frequência é a padrão. A `PortaDeMentira` do kit recusa o mesmo, com o mesmo
código.

| modo | quantos | os params, na ordem |
| --- | --- | --- |
| `Off` | 0 | nenhum |
| `Rigid` | 2 | posição (0 a 9), força (0 a 255) |
| `SimpleRigid` | 1 | força (0 a 8) |
| `Pulse` | 0 | nenhum |
| `PulseA` | 3 | início (0 a 9), fim (0 a 9), força (0 a 255) |
| `PulseB` | 3 | início (0 a 9), fim (0 a 9), força (0 a 255) |
| `Resistance` | 2 | início (0 a 9), força (0 a 8) |
| `Bow` | 4 | início (0 a 8), fim (1 a 9), força (0 a 8), estalo (0 a 8) |
| `Galloping` | 5 | início (0 a 8), fim (1 a 9), primeiro pé (0 a 7), segundo pé (0 a 7), frequência (0 a 255) |
| `SemiAutoGun` | 3 | início (2 a 7), fim (3 a 8), força (0 a 8) |
| `AutoGun` | 3 | início (0 a 9), força (0 a 8), frequência (0 a 255) |
| `Machine` | 4 ou 6 | início, fim, força e frequência (com 6, a forma antiga), sem faixa: o Hefesto encosta cada um na dele |
| `Feedback` | 2 | posição (0 a 9), força (0 a 8) |
| `Weapon` | 3 | início (0 a 9), fim (0 a 9), força (0 a 255) |
| `Vibration` | 3 | posição (0 a 9), amplitude (0 a 8), frequência (0 a 255) |
| `SlopeFeedback` | 4 | início (0 a 9), fim (0 a 9), força do início (1 a 8), força do fim (1 a 8) |
| `MultiPositionFeedback` | 10 | dez forças (0 a 8), uma por zona |
| `MultiPositionVibration` | 11 | frequência (0 a 255), dez forças (0 a 8), uma por zona |
| `Custom` | 8 | modo do firmware (0 a 255), sete bytes (0 a 255) |

## O teto e o mais forte

Toda escrita de extensão (`luz.set`, `vibracao.set`, `gatilho.set`, `haptica.tocar`, `som.tocar`, `leds.set` e `luz_do_mic.set`) vai <!-- ref-externa: método da porta das extensões, não do daemon -->
à fonte de fora do tato vivo (`FonteDeFora` em `src/hefesto_dualsense4unix/daemon/subsystems/tato_vivo.py`), que
divide o mesmo teto dos efeitos do Hefesto: 12 escritas por segundo por controle e 40 no total. A escrita que não
cabe recebe `-32014`, nunca o silêncio. A ordem é sempre a mesma: o modo, o mais forte, o teto.

- **O modo.** No Modo Nativo o jogo fala direto com o controle: a vibração, o gatilho, a háptica e a luz do
  microfone recusam com `-32011` e `data: {vence: "jogo", canal, modo: "nativo"}`; a barra de luz (`luz.set`), as
  luzes de jogador (`leds.set`) e o som no alto-falante (`som.tocar`) ficam com a extensão enquanto o jogo não os
  escreve (desde 20/12/2026, `CANAIS_QUE_O_NATIVO_DEIXA`): o serviço vê a luz e as luzes que o jogo manda pelo
  controle virtual e o som do jogo no alto-falante do controle, e no canal em que vê o jogo, recusa só aquele. Desde
  22/12/2026, a seção daquele controle entregue à extensão (a pílula em `extensao:<id>` na Vibração, nos Gatilhos,
  na Luz ou nos Controles) vence o Modo Nativo da aba Jogar (o estilo Nativo do perfil saiu na mesma data, e o
  perfil que o tinha carrega sem estilo): todo canal dessa seção (`SECAO_DO_CANAL`) fica com a extensão, escreva o
  jogo ou não, no `pedir`, no `corpo.ligar`, no `alto_falante.ligar` e no `acessivel.ligar` (pela seção Controles).
  Nos motores, o `vibracao.set` chega ao `rumble.set` com a extensão que pede e escreve onde a Vibração é dela (o zero
  passa só para quem acendeu), e o padrão dos motores do `corpo.ligar` toca ali também, com o tipo e a força dela,
  nunca o padrão do perfil. A seção em automático segue como acima. No Steam Input a Steam pinta a barra e as luzes, e toda escrita recusa com `data.modo: "steam_input"` e a frase do
  Steam Input. A recusa do modo não conta nas recusas da extensão (nem no «Barrada»). Sem jogo em cena a escrita
  sai: não há a quem ceder. A recusa da seção (a regra das duas classes em «O modo de aba») leva
  `data.motivo: "secao"`, a `secao` e o `modo` que vale nela. Desde 22/12/2026, a recusa pelo modo ou pela seção deixa a linha `mods_porta_calada` no diário do serviço
  (`mod`, a `cor` do controle, `canal`, `motivo` em `modo=<modo>` ou `secao=<secao>`, `estado`), uma vez quando
  começa ou muda e outra quando acaba (o mesmo pedido passa ou a extensão sai), por extensão, controle e canal.
- **O mais forte.** Em cada canal sai o pedido mais forte, do jogo ou de uma extensão, sem soma e sem dono fixo.
  A força, de 0 a 1, é a amplitude de cada motor (o esquerdo é o `forte`, o direito o `fraco`); no gatilho, a
  maior força que o modo aplica em qualquer zona, de 1 a 8 (desligado e frequência 0 valem 0), e o empate fica com
  o que já vale; na luz, o maior componente do RGB vezes o brilho, e até 10 % de diferença vence o pedido mais
  recente; na háptica, o pico do padrão vezes a `forca`, por lado, e a troca de vencedor espera 50 ms. Na
  vibração, o motor que a extensão não venceu fica com o valor de quem vence.
- **O prazo.** Um pedido sem `ate_ms` vive 3 s. Com `ate_ms` (até 300 s), o pedido que perde fica vivo, responde
  `{status: "coberto", vence}` e sai sozinho quando volta a ser o mais forte. O pedido sem prazo que perde
  recebe `-32011` com `data: {vence: "jogo" | "extensao:<id>", canal}`. Um pedido com tudo em zero solta o canal
  sem gastar o teto.
- **A háptica e o som.** O áudio nunca cruza a porta: a extensão registra o padrão uma vez (`haptica.registrar`, <!-- ref-externa: método da porta das extensões, não do daemon -->
  `som.registrar`; até 16 golpes de até 4 s, 32 padrões por extensão; o `id` em minúsculas) e pede pelo `id`.
  O padrão com `repete` toca no `bpm` pedido até o prazo, e o teto conta o pedido, não cada batida. O
  `som.tocar` com `som: "recorte"` toca no alto-falante o recorte do estalo do jogo cujo `t` veio no `jogo.som`.
  Com `dura_s` (de 0,05 a 5), o som se corta naquela duração; o som mais curto que o corte toca inteiro.
- **O rádio.** Pelo Bluetooth, sem vaga na ponte do controle, o `haptica.tocar` toca o mesmo padrão em pulsos do <!-- ref-externa: método da porta das extensões, não do daemon -->
  motor (`pelo_motor: true`) e o `som.tocar` recusa com `-32015`.
- **As luzes de jogador.** O bit 0 da `mascara` é a luz da esquerda. No fim do `ate_ms` o serviço devolve as luzes
  que o controle mostrava antes.
- **A luz e o gatilho.** A escrita do `luz.set` e do `gatilho.set` vai a uma camada própria do controle, acima do <!-- ref-externa: método da porta das extensões, não do daemon -->
  perfil e da escolha da aba, e nunca vira escolha da aba. A camada some quando o pedido vence (`ate_ms`, ou os
  3 s do pedido sem prazo), quando o pedido sai todo em zero (no gatilho, `Off`) e quando a extensão sai: o
  controle volta ao valor resolvido de antes, o perfil ou a escolha da aba, por controle e por lado do gatilho, sem
  devolver duas vezes. O controle que sai de verdade leva a camada; o que só troca de cabo para rádio, ou de rádio
  para cabo, mantém. A escrita que entra na camada responde com `devolve: true` junto do resultado do serviço: a
  extensão sabe que não precisa do `Off` no fim do efeito.

## A extensão de lançador

A extensão de tipo `lancador` e `processo`, com a permissão `lancador`, entrega os jogos que conhece
por `lancador.jogos`. A lista inteira substitui a anterior, até 5000 jogos:

- `chave`: a identidade do jogo na extensão (até 120 letras, sem repetir na lista);
- `nome`: o que a tela mostra (até 120 letras);
- `abrir`: o comando que abre o jogo, de 1 a 64 termos. O primeiro é um dos `lancador.comandos` do manifesto;
  outro qualquer é recusado com `-32010`, e o manifesto sem `lancador.comandos` não entrega jogo;
- `janela`: o app-id da janela do jogo, só quando a janela é dele (vazio, se não);
- `titulo_do_jogo` (desde 08/12/2026): o que distingue o jogo no título da janela do emulador, até 64 letras
  imprimíveis; o torto fica vazio, sem derrubar o jogo (a mesma régua da linha do leitor).

A forma errada volta `-32003`, com a frase. A interface lê a lista pelo IPC do serviço (o `ipc.sock`):
`mods.jogos {mod}` devolve `{mod, jogos}`, a última lista que aquela extensão entregou, e a lista vazia sem
conexão viva da extensão. O leitor da biblioteca do lançador mora na extensão, nunca no serviço.

Com a permissão `pedir:lancador.abrir` (desde 14/11/2026), a extensão pede `lancador.abrir {chave}` para abrir um
jogo da própria lista: o serviço abre o `abrir` daquele jogo fora da caixa e fora do serviço, com o ambiente limpo,
pelo `hefesto-launch` (o mesmo ambiente do jogo da Steam, quando ele está instalado); o perfil vale pela janela do
jogo, como o de todo jogo da extensão. Sem a permissão volta `-32010`; a chave de outra extensão volta `-32010`;
a chave que a extensão não entregou volta `-32003`; o jogo que não abre volta `-32013` («o jogo não abriu»; o
motivo fica no diário do serviço). O primeiro termo do `abrir` é um dos `lancador.comandos` do manifesto, e os
outros são o id do jogo: letras, dígitos e `_ . + , ( ) -`, sem começar por `-`; a opção, o endereço
(`esquema:`) e o `=` voltam `-32010`. Fora da caixa só abre lançador conhecido: o comando de um lançador de
fábrica, ou o mesmo arquivo (pelo `realpath`) do `Exec` de um atalho `.desktop` das pastas de aplicativos do XDG
(`$XDG_DATA_HOME` e `$XDG_DATA_DIRS`) com `Categories` `Game` ou `Emulator`; outro programa volta `-32013`, e a
recusa do shell, do interpretador e do lançador genérico segue como segunda trava. O jogo nasce numa pasta de
trabalho vazia da pasta de execução do Hefesto, nunca na `HOME`. Um Hefesto
mais velho responde `-32601` ao método e recusa o manifesto que pede a permissão nova, com a frase
«permissão desconhecida»; a extensão mostra a frase.

Cada `lancador.comandos`, cada porta de `portas` (dos dois lados, pelo número), o `fixador.executar`, o
`aplicador.executar`, cada `fontes` do leitor, do fixador, do configurador e do aplicador e o `atalhos_dos_jogos` são linhas do «sim», como as permissões. O registro guarda os aceitos
(`alcances_aceitos`): a versão que acrescenta um deles desliga até o «sim» de novo, e a atualização sozinha a deixa
esperando o «Atualizar». O «sim» gravado antes dessas linhas ganha, uma vez só, as do manifesto instalado.

A aba 07 pede o `mods.jogos` de cada extensão de lançador ligada e sem leitor, e a extensão vira uma linha
da lista, ao lado da Steam e do Heroic, com a contagem dos instalados («2 jogos»). Desligada ou
desinstalada, a linha some.

### O ambiente do jogo que a extensão abre

O jogo que abre pelo `lancador.abrir` recebe o ambiente que o jogo da Steam recebe:
a roupa do pad e as variáveis do modo. O serviço o abre com a identidade `jogo:<id da extensão>:<chave>` na
variável `HEFESTO_JOGO`, e o `hefesto-launch` a aceita no lugar do `SteamAppId`: pede ao serviço o ambiente daquela
chave (`daemon.status {jogo}`) e, sem resposta própria, lê o `default.env`, o do modo do computador: o serviço não
grava arquivo por chave de jogo de fora, como grava o `steam_app_<appid>.env`. A forma
é uma só, conferida dos dois lados: o id da extensão (minúsculas, dígitos, `-` e `_`, até 32) e a chave (letras,
dígitos, `.`, `-` e `_`, até 120, começando por letra ou dígito). A chave fora dessa forma abre o jogo sem a
identidade, como o jogo sem appid, e o diário do serviço diz `launch_jogo_de_fora_sem_identidade`. Quando a Steam
abre o jogo, o `SteamAppId` vence. A lista de exclusão e a memória dos jogos leem a mesma chave.

### O bloco `lancador` do manifesto

O tipo `lancador`, o bloco `lancador` e a permissão `lancador` andam juntos, e a instalação recusa, com a
frase, o manifesto em que falta um deles ou cujo bloco não serve. O bloco aceita só estes campos:

- `rotulo` (exigido): o nome do lançador na aba Experimental, de 1 a 60 letras;
- `atalhos` e `comandos` (pelo menos um dos dois): os nomes do `.desktop` (`net.lutris.Lutris`) e os
  comandos do `PATH` (`lutris`) que dizem que o lançador está instalado; o primeiro termo de cada `abrir`
  tem de ser um dos `comandos`;
- `janelas`: os app-ids das janelas que o lançador abre, para o perfil «todos os jogos» e, com o título, para o
  perfil de cada jogo (abaixo, «O perfil do jogo»);
- `titulo_do_jogo`: a expressão (`re.search`) que o `titulo_do_jogo` de cada jogo tem de casar;
- `janelas_do_programa` (desde 08/12/2026): os app-ids da janela do próprio lançador, que nunca ativa perfil (com
  o lançador na frente, o perfil fica no último jogo), e o programa dele, quando lê o controle, não conta como jogo
  aberto;
- `processos` (desde 08/12/2026): os nomes do executável do emulador; o `jogo.identidade` diz o id da extensão em
  `emulador` quando o jogo roda num deles;
- `assinatura` (desde 08/12/2026): o nome de uma variável de ambiente que marca o processo do jogo aberto pelo
  lançador (como a `UMU_ID`), a mesma pergunta que «quem lê o controle» faz;
- `leitor`: o leitor da biblioteca, abaixo;
- `fixador`: como fixar o Proton dos jogos do lançador, abaixo.
- `configurador` (desde 05/12/2026): como ligar o movimento e o toque do controle no emulador, abaixo.
- `aplicador` (aceito desde a 0.9.6.0; o Hefesto o chama a partir da versão seguinte): como gravar o ajuste de cada
  jogo no arquivo de configuração dele, abaixo.
- `atalhos_dos_jogos` (desde 29/11/2026): `true` pede ao Hefesto o atalho de menu de cada jogo instalado, abaixo.
  Só vale com o `leitor` e os `comandos`; outro valor recusa o manifesto. Não é o `atalhos` (a lista de nomes do
  `.desktop` do próprio lançador).
- `configuracao` (desde 29/11/2026): o comando que a engrenagem da extensão abre quando a extensão não tem opções, uma
  lista de 1 a 8 textos sem caractere de controle. O primeiro é um nome nu, que só o `PATH` acha (nunca o arquivo de
  mesmo nome na pasta da extensão), ou um arquivo da extensão escrito como `./caminho`, sem `..` e sem link para fora;
  o texto do «sim» mostra esse primeiro como está escrito. Roda solto da interface, fora da caixa, sem shell e com o
  ambiente mínimo da sessão gráfica, e o «sim» o mostra como «Abrir fora da caixa». A engrenagem só aparece e só abre
  com a extensão ligada e o «sim» em dia (nenhuma permissão nova, nenhum aviso por ver, nada esperando o «sim»), e o
  clique refaz a conferência do comando. Sem ele e sem opções, a extensão não tem engrenagem.

As listas vão até 16 itens (os `atalhos`, os `comandos`, as `janelas`, as `janelas_do_programa`, os `processos`); as
`fontes` do leitor têm teto próprio, abaixo. O núcleo aprende as janelas, os processos e as assinaturas pela união dos
manifestos de fábrica e das extensões ligadas; os nomes que ainda guarda, das extensões que não declaram os campos,
saem com a sprint de cada uma.

### O perfil do jogo

Desde 08/12/2026, todo jogo que o leitor ou o `lancador.jogos`
entrega ganha o seu perfil, e a identidade dele é `jogo:<id da extensão>:<chave>`, nunca a classe da janela. A
regra do perfil é uma só, na semeadura e no «Criar» da aba Experimental (`profiles/loader.regra_do_jogo`):

- a janela que é só do jogo (`janela`, ou o `steam_app_<N>` do jogo pelo Proton) é a regra inteira;
- no emulador, a regra é a janela do emulador E o título do jogo entre limites de palavra. A janela do
  emulador são os `atalhos`, os `comandos` e as `janelas` do bloco, as mesmas do perfil «todos os jogos», e a
  `janela` que o leitor repete em mais de um jogo também é do emulador;
- o jogo sem janela própria e sem título fica no «todos os jogos», que segue valendo para a ROM sem título.
- desde 24/12/2026, só o jogo ganha perfil sozinho: o programa que a extensão declara e o nome dela não viram perfil.

Entre os perfis que casam a janela, vence o que o Hefesto criou sozinho para o jogo, antes da prioridade, e
entre dois títulos que casam vence o mais longo.

### O leitor no manifesto

A extensão só de `lancador` (sem `processo`) declara o leitor no `lancador.leitor`, e a interface o roda
numa caixa só de leitura, sem rede (`bwrap`), quando a biblioteca muda. A `HOME` da caixa nasce vazia e recebe, só
de leitura, as pastas visíveis da `HOME` (sem ponto: onde moram as pastas de jogos que a configuração aponta), cada
fonte (o que o padrão casa, e o `-wal`, o `-shm` e o `-journal` do banco ao lado, nunca a pasta inteira) e as pastas da
última leitura que, pelo caminho real, moram na pasta do mesmo programa de uma fonte; o resto (`.ssh`, `.gnupg`, as
outras pastas de `.config`) não existe ali. O `/run` da caixa nasce vazio, com uma exceção: o `/run/media`, onde o
udisks2 monta o disco removível (`/run/media/<usuário>`), volta só de leitura quando existe, e a caixa do fixador faz o mesmo:
a pasta de jogos num disco externo se lê ali como fora da caixa:

- `executar`: o comando, a partir da pasta da extensão (`["python3", "-I", "leitor.py"]`);
- `prazo_s`: o prazo da leitura, em segundos;
- `fontes`: os arquivos e as pastas que o leitor lê, relativos à `HOME`, até 32 (as do `fixador` seguem em 16), numa pasta visível da `HOME` ou na pasta de um
  programa em `.config/<programa>`, `.local/share/<programa>` ou `.var/app/<id>`. Para valer também para quem muda o
  `XDG_CONFIG_HOME` ou o `XDG_DATA_HOME` (`$HOME/.cfg`), a extensão declara a fonte com o prefixo `$XDG_CONFIG_HOME/` ou `$XDG_DATA_HOME/` (`$XDG_CONFIG_HOME/dolphin-emu/Dolphin.ini`):
  o Hefesto resolve pelo ambiente, ou pela pasta padrão quando ele não a muda, e só quando a pasta cai sob a `HOME` e
  fora do que roda na sessão (do contrário a fonte não entra na caixa); as regras abaixo valem sobre a pasta padrão
  (`$XDG_CONFIG_HOME/systemd` é recusada como `.config/systemd`), e nenhuma outra variável vale. O prefixo entra depois
  da 0.9.5.4, com a mesma `api` 2: o Hefesto de antes não o recusa, lê `$XDG_CONFIG_HOME` como o nome de uma pasta e
  não acha nada, então a extensão que o usa declara no `hefesto` a versão que o traz. A linha do «sim» diz a pasta
  resolvida de quem usa («Alcançar ~/.config/dolphin-emu/Dolphin.ini.», ou `~/.cfg/...` com o XDG mudado), nunca a
  variável: sem o XDG mudado a linha sai igual à da fonte literal e o «sim» aceito vale; a fonte que não entra na caixa não
  pede «sim». Nunca o que roda na sessão ou
  guarda chave (os rc de shell, `.config/autostart`, `.config/systemd`, `.config/environment.d`, `.config/fish`,
  `.config/zsh`, as pastas do próprio Hefesto, `.local/share/applications`, `.local/bin`, `.local/lib`,
  `site-packages`, `.ssh`, `.gnupg`; o padrão que os alcança também recusa). A mudança de um deles é o que faz a
  leitura sair de novo. A fonte sem `*` conta só pela própria data, e a data de uma pasta muda quando um
  arquivo entra ou sai da pasta, não quando um arquivo de dentro muda no lugar: para a pasta que o leitor
  percorre, declare o padrão (`.config/retroarch/playlists/*.lpl`; o `*` vale só no último pedaço), que
  conta a pasta e cada arquivo que casa. A fonte que é uma pasta, sem `*` (a pasta dos Proton, `.local/share/lutris/runners/wine`, ou
  `.local/share/Steam/compatibilitytools.d`), volta inteira à caixa, só de leitura: o leitor que pergunta se um arquivo
  daquela pasta existe o vê, e a data da pasta conta na assinatura. O que o leitor procura fora das `fontes` e das
  pastas visíveis da `HOME` não existe na caixa: quem olha o Proton em `.steam/steam` perde a janela do jogo ali
  dentro e a acha fora da caixa.

O leitor imprime uma lista JSON, um objeto por jogo: `chave` e `nome` são exigidos; `caminho`,
`titulo_do_jogo` (que casa o `lancador.titulo_do_jogo` do manifesto), `janela` (o app-id da janela do
jogo, só quando a janela é dele: a do emulador vai em `lancador.janelas`), `proton` (a versão do Proton do jogo, que conta no «Proton que sobra»), `abrir` (o comando que abre o jogo,
de 1 a 64 termos, como no `lancador.jogos`; só o atalho de menu o lê) e `instalado` (verdadeiro quando falta) são
opcionais. A linha torta sai sozinha, e as outras ficam.

O leitor que percorre uma pasta escolhida no emulador (a pasta de jogos que o `.ini` aponta, em qualquer
disco) imprime o objeto `{"jogos": [...], "pastas": [...]}`: `jogos` é a mesma lista, e `pastas` são os
caminhos absolutos que ele percorreu (a pasta de jogos e cada subpasta aberta), até 64. São saída da extensão: na
caixa, a `HOME`, a raiz, o escondido do topo da `HOME` e a pasta de outro programa não voltam. A data de cada pasta
da última leitura entra na assinatura das bibliotecas, e o jogo que entra na assinatura faz a leitura sair de novo.
A pasta torta (relativa, vazia, com byte nulo) sai sozinha; a lista sem o objeto continua valendo.

#### Os tetos da leitura, e o corte que se diz

A saída do leitor tem teto: 1 MiB (`SAIDA_MAXIMA_DO_LEITOR`), 5000 jogos (`JOGOS_MAXIMOS_DO_LEITOR`) e 64 pastas, e
o prazo do manifesto (`prazo_s`, até 10 s). O leitor para com folga abaixo deles (o teto de bytes das extensões da
casa é 1 000 000) e diz que cortou no campo opcional `cortada` do objeto, um texto curto de até 120 letras («a lista
passou de 1000000 bytes», «uma pasta não abriu»); `true` vale como «o leitor parou antes de listar tudo».

- A biblioteca com `cortada` chega **lida**, com os jogos que vieram, e o aviso «a lista veio cortada: …» no erro
  da biblioteca. A lista cortada segue como dúvida para quem precisa da lista inteira (a limpeza do Proton não apaga o que um jogo que
  faltou pode usar, e o atalho de menu de um jogo não sai por ele não estar na lista cortada).
- A saída que passa do teto de bytes sem o leitor ter avisado (um leitor sem a cura) não derruba a biblioteca: os
  jogos que vieram inteiros no começo ficam, e o último, partido no meio, sai; só a saída sem nenhum jogo inteiro é
  «não pôde ser lida». A lista de mais de 5000 jogos fica com os 5000 primeiros, e as pastas que o corte levou não
  atualizam as da última leitura.
- O leitor que sai com código diferente de zero entra no erro com a última linha do que escreveu no stderr, de uma
  linha só e sem caminho da `HOME` (cada caminho vira `~`): «o leitor saiu com o código 1 · PermissionError: …». O
  stderr de um leitor que saiu com zero não entra em nada.
- O leitor percorre com `os.scandir` em pilha, filtra ao visitar e conta os arquivos vistos e o relógio; a pasta que
  não abre (sem permissão, sumida) não derruba a leitura: os jogos das outras pastas ficam, e o `cortada` diz que
  uma pasta não abriu.

### O atalho de menu dos jogos

Com `lancador.atalhos_dos_jogos: true`, o Hefesto mantém um `.desktop` por jogo instalado que o leitor entrega com
`abrir`, em `$XDG_DATA_HOME/applications`, de nome `hefesto-<id da extensão>-<chave>.desktop`: `Name` é o `nome` (numa
linha só, sem caractere de controle), `Exec` é o `abrir` com o primeiro termo no caminho absoluto, pela mesma regra do
`lancador.abrir` (o primeiro termo é um dos `comandos`, os outros são o id do jogo, e o comando é de um lançador
conhecido); com o `hefesto-launch` instalado e executável, o `Exec` abre por ele com a identidade do jogo, a mesma
linha que o `lancador.abrir` monta: `env HEFESTO_JOGO=jogo:<id>:<chave> <hefesto-launch> <abrir>` (a chave fora da
forma abre pelo `hefesto-launch` sem a identidade). O atalho roda com o ambiente da sessão, que já é o de fora do
serviço; quando o `hefesto-launch` entra ou sai, o atalho que ainda é do Hefesto ganha o `Exec` novo na leitura
seguinte. Os outros campos: `Categories=Game;`, `StartupWMClass` é a `janela` quando há, `Icon` é o do `.desktop` do próprio lançador
(`lancador.atalhos`) ou `applications-games`, e `X-Hefesto-Extensao` traz o id da extensão: esse atalho não entra como
jogo «Instalado aqui» (o jogo já vem do leitor) nem atesta que o comando é de um lançador. É a mesma leitura que o
Hefesto já faz quando a impressão das `fontes` muda, e também sai no «ligar»; o «desligar» e o «remover» levam os
atalhos, e a releitura leva os da extensão que deixou de pedir (desligada por qualquer caminho, removida, ou sem o
campo). A linha do «sim» diz que a extensão põe um atalho de cada jogo no menu de aplicativos.

O registro (`atalhos-dos-lancadores.json`, ao lado do das extensões) guarda o sha256 de cada atalho que o Hefesto
escreveu. Só o arquivo que ainda é o escrito se reescreve ou se apaga: o jogo que sai da lista, ou deixa de estar
instalado, perde o atalho; o atalho que a pessoa editou fica e deixa de ser do Hefesto; o que foi apagado não volta
enquanto o jogo estiver na lista; o arquivo de mesmo nome que o Hefesto não escreveu, e o link, nunca se tocam. Leitura
que não chegou inteira (`estado` diferente de `LIDO`, ou com linhas que não serviam) não tira atalho nenhum.

#### O emulador e a ROM

O emulador abre o jogo pelo caminho da ROM, e a regra do `abrir` aceita, no atalho, um termo com `/` só quando ele é o
`caminho` que o leitor entregou para aquele mesmo jogo e passa em tudo isto: o
caminho é absoluto, sem quebra de linha e sem `..`; nem ele, pelo texto, nem o seu `realpath` caem onde um processo de
extensão escreve (as pastas da caixa, isto é, o código e os dados das extensões, `/dev` e `/proc`, e as `fontes` do
fixador e do configurador desta e de toda extensão ligada); o `realpath` é um arquivo regular; e ele mora dentro da
cerca. A cerca são as `pastas` da última leitura e as `fontes` do leitor (até o primeiro curinga), menos a pasta ampla
demais e a pasta que um processo de extensão escreve. Ampla demais é a raiz, o que fica acima da `HOME` e a própria
`HOME`; na `HOME`, a pasta escondida que não é a pasta de um lançador ou que alcança o que roda na sessão; fora da
`HOME`, a pasta que não existe ou não é da pessoa (o sistema: `/usr`, `/etc`, `/sys`, `/tmp`), o primeiro nível do
disco, um ponto de montagem inteiro, `/media/<pessoa>` e `/run/media/<pessoa>`, e o que a caixa do leitor esconde (a
execução da sessão) ou monta (`/dev` e `/proc`), salvo um disco em `/media` ou `/run/media`. O `Exec` leva o `realpath`
conferido, e não o caminho do leitor: o link trocado depois da conferência não muda o que o atalho abre. O leitor do
emulador entrega, então, `caminho` e `abrir` com o mesmo texto, por exemplo `{"chave": "jogo", "caminho":
"/home/x/Jogos/jogo.3ds", "abrir": ["azahar", "/home/x/Jogos/jogo.3ds"]}`, e as `pastas` que percorreu. Outro caminho
segue recusado, como o link que sai da cerca, e o `lancador.abrir` segue sem caminho nenhum. O jogo que fica sem atalho
vai ao diário do serviço (`atalho_do_jogo_sem_atalho`, com o motivo numa linha de até 160 caracteres, uma vez por jogo e
motivo; cada releitura troca os motivos lembrados pelos da leitura nova). O `mod validar` da pasta da extensão não roda
o código da pasta: com `--ler-os-jogos`, roda o leitor sempre na caixa (sem `bwrap`, não lê) e diz quantos jogos instalados
não ganhariam o atalho, e por quê.

### O fixador no manifesto

O Proton fixado vale para todo jogo instalado, de qualquer lançador.
O Hefesto não conhece o formato da configuração de um lançador que é extensão: quem sabe fixar é a configuração, pelo
`lancador.fixador`. O vigia da Steam, o install e o «Aplicar soluções» o rodam na mesma caixa do leitor, sem
rede, com a `HOME` só das `fontes`, graváveis, e das pastas da última leitura; o «sim» da extensão lista as `fontes`
do fixador:

- `executar` e `prazo_s`: como no leitor;
- `fontes` (exigido): o que o fixador escreve, relativo à `HOME`, até 16 (o `*` vale só no último pedaço).

O ambiente traz `HEFESTO_PROTON_NOME` (o nome da versão, `GE-Proton11-7-x86_64`), `HEFESTO_PROTON_PINO` (a pasta
dele, quando está instalado na Steam) e `HEFESTO_PROTON_TARBALL` (o tarball conferido, no cache). O fixador
imprime `{"fixados": N, "fora": [{"nome": …, "porque": …}]}`: `fixados` conta as escolhas reescritas, e cada
item de `fora` é um jogo que ele não fixou, que a aba Experimental mostra no cartão do lançador com o porquê.
O `porque` é um texto curto ou uma das razões que o Hefesto já sabe dizer: `pelo_wine`, `ainda_nao`, `ilegivel`,
`sem_o_pino` e `aberto`. Com uma delas, o item sem `nome` vale para o lançador inteiro.
Sem fixador, os jogos que o leitor diz noutro Proton aparecem ali como fora do Proton fixado.

#### O fixador de fábrica

O lançador de fábrica (`mods/de_fabrica/<id>`) pode trazer o `fixador.py` ao lado do manifesto. Ele vem no pacote, e o
Hefesto o roda sem a caixa e sem o «sim». Dois campos do bloco `lancador` só valem ali:

- `cartao`: `false` deixa o lançador sem cartão na aba Experimental; o que ele não fixou sai na linha «Outros», com o
  `rotulo`;
- `proton_em` (exigido com o `fixador`): quais das `fontes` são pastas em que o lançador procura o Proton. As outras
  `fontes` dizem se ele tem jogo aqui, e sem nenhuma delas no disco o fixador não roda.

O ambiente ganha `HEFESTO_FIXADOR` e `HEFESTO_PROTON_EM`. O segundo é um objeto JSON que liga cada pasta do `proton_em`,
pelo caminho absoluto, à pasta do Proton que vale ali, ou ao texto vazio quando não há. O primeiro diz o que fazer:

- `fixar`: escreve a configuração, com a cópia de antes;
- `medir`: não escreve nada e diz o que está fora;
- `aberto`: o programa está aberto (um processo deste lar com o nome de um dos `comandos`); não escreve nada e diz
  `aberto`.

Antes de fixar, o Hefesto pede um `medir` e lê o `proton_em` da resposta, a lista das pastas que têm jogo pelo Proton.
Só nelas ele extrai o Proton conferido do cache, e nunca numa pasta que o manifesto não declarou.

### O configurador no manifesto

O emulador que lê o servidor DSU do Hefesto (o Dolphin, o Azahar) só recebe o giro e o toque do controle com a
configuração do emulador apontada para o servidor, e quem sabe o formato do arquivo é a extensão, pelo
`lancador.configurador`. O ⋮ da extensão ligada que o
declara ganha «Ligar movimento e toque», logo depois do «Atualizar»; ligado, o mesmo item vira «Desfazer movimento e
toque». Com o emulador aberto (um processo deste lar com o nome de um dos `comandos`), o item fica apagado, com a
dica «Feche o <rótulo> antes», e o clique recusa sem rodar nada. O Hefesto o roda na caixa do fixador, sem rede,
com a `HOME` só das `fontes`, graváveis; o «sim» da extensão lista as `fontes` do configurador:

- `executar` e `prazo_s`: como no leitor;
- `fontes` (exigido): a pasta de configuração do emulador, relativa à `HOME`, até 16.

O ambiente traz `HEFESTO_CONFIGURADOR` (`estado`, `ligar` ou `desfazer`), `HEFESTO_DSU_PORTA` (a porta do servidor
DSU do `maquina.json`) e `HEFESTO_DSU_JOGADORES` (desde a 0.9.6.0: quem joga agora, os números dos jogadores separados
por vírgula, na ordem em que o jogo os vê: `2` ou `3,1,2`). O jogador N do Hefesto é o slot N-1 do servidor, em qualquer
modo do controle, no cabo e no rádio. O emulador de um controle só usa o primeiro da lista; o de vários segue a lista.

- Quem joga mudou: no `estado`, se o slot gravado não é mais o de quem joga, o configurador responde
  `{"aplicado": false}`, sem `motivo` (o `motivo` apagaria o item). O item volta a «Ligar movimento e toque», e o
  clique grava o slot certo por cima, sem refazer a cópia.
- Lista vazia («Controlar o PC», nenhum controle): o `estado` não muda por isso, e o `ligar` mantém o slot gravado ou,
  sem nenhum, usa o 0. Ausente (o Hefesto de antes, ou o serviço parado), vale o mesmo.
- A lista sai da tabela do servidor DSU, no campo `dsu_jogadores` do `daemon.state_full`.

O configurador imprime `{"aplicado": bool}`, depois da ação, e o `motivo` quando não pode
aplicar (desde 05/12/2026: um texto curto, até 80 letras, imprimível, numa linha; o que passa disso não chega). Sem
aplicar, o `motivo` vai à dica do item, que fica apagado como com o emulador aberto, e o clique recusa com ele
(«Seus ajustes do Dolphin são um atalho; ligue à mão no Dolphin», quando o arquivo do emulador é link e a caixa não
vê o alvo). A cópia do que estava lá é dele: o `ligar` a guarda uma vez, e o `desfazer` a devolve, sem tocar um link.

### O aplicador no manifesto

O lançador que guarda a configuração de cada jogo num arquivo próprio recebe por ali o ajuste que o Hefesto decide para
aquele jogo. O Hefesto diz os pares de ambiente; a extensão os grava no formato do lançador dela, pelo
`lancador.aplicador`, e não escolhe nenhum. O Hefesto o roda na caixa do fixador, sem rede, com a `HOME` só das
`fontes`, graváveis, e das `fontes` do leitor, só para ler:

- `executar` e `prazo_s`: como no leitor;
- `fontes` (exigido): as pastas dos arquivos de jogo, relativas à `HOME`, até 16. Declare a pasta (`.../games`), não o
  `*.yml`: o arquivo que a caixa traz sozinho não se troca por outro. O «sim» as lista e diz que a extensão escreve no
  arquivo de configuração de cada jogo.

O ambiente traz a ação em `HEFESTO_APLICADOR`, e a entrada padrão traz o pedido, um objeto JSON:

```json
{"pares": {"NOME": "valor"},
 "pares_do_proton": {"OUTRO": "1"},
 "chaves_do_proton": ["OUTRO"],
 "jogos": [{"arquivo": "/caminho/do/jogo.yml", "registro": null}]}
```

- `pares`: entram no ambiente de todo jogo do pedido. A chave que o arquivo já tem é de quem usa, e fica.
- `pares_do_proton`: entram só no jogo que abre pelo Proton, todos juntos ou nenhum: se uma das `chaves_do_proton` já
  está no arquivo pela mão de quem usa, nenhum entra.
- `chaves_do_proton`: a que o `registro` diz que a extensão pôs e que não cabe mais ao jogo (ele saiu do Proton) sai.
- `registro`: o que a extensão devolveu da última vez para aquele arquivo, ou `null`. É o Hefesto que o guarda.

As ações:

- `estado`: não escreve nada. `aplicado` é `true` quando não há o que mudar, e o `registro` é o que valeria depois do
  `aplicar`. O Hefesto o guarda antes de pedir a escrita, para a volta existir mesmo se a máquina cair no meio;
- `aplicar`: grava e devolve `aplicado: true` com o `registro`;
- `devolver`: tira os pares e responde `aplicado: false`. O arquivo que ninguém mudou desde então volta byte a byte; no
  que mudou, saem só os pares do `registro`.

A resposta diz, por jogo, o que foi feito, e o `motivo` curto (até 80 letras, numa linha) quando não deu:

```json
{"jogos": [{"arquivo": "/caminho/do/jogo.yml", "aplicado": true,
            "registro": {"antes": "o texto de antes", "depois": "o sha256 do texto novo",
                         "pares": [["NOME", "valor"]], "moldura": ["system", "env"]}}]}
```

- `antes`: o arquivo inteiro como estava, ou `null` quando outro programa o mudou depois do último ajuste;
- `depois`: o sha256 do arquivo que a extensão gravou;
- `pares`: os que a extensão pôs; `moldura`: as seções que ela criou para eles e que saem quando esvaziam.

O jogo que a resposta não traz, a resposta que não chega no prazo e a que não é este JSON contam como não aplicado. A
resposta sobre um arquivo que o Hefesto não pediu é ignorada. O arquivo que é link não se segue: responda `aplicado:
false` com o `motivo`. Quando a extensão é removida, o próprio Hefesto devolve o arquivo pelo `registro`.

Os lançadores que eram de fábrica e saíram em 19/10/2026 (o Lutris, o RetroArch, o Dolphin e o mGBA)
estão em `mods/viraram_extensao.json`, com o endereço do repositório de cada um; o Azahar e o KytyPS5
nascem como extensão. Quem tem a
pasta de um deles no disco e não tem a extensão lê na 07 uma linha que diz que ele virou extensão, com o
endereço; nada se instala sozinho.

## O Hefesto que a extensão pede

O campo `hefesto` do manifesto (opcional) é a versão mínima do Hefesto que a extensão exige, números separados
por ponto (`"0.9.6"`; `0.9` vale `0.9.0.0`). A porta (`api`) só sobe quando o contrato quebra; o que entra na 2 sem
mudar a faixa (campo novo, permissão nova) a extensão declara por este campo. O Hefesto lê o `hefesto` ANTES de validar
os outros campos: o que é mais novo que este recusa com a frase de produto (o nome da extensão, `pede o Hefesto X ou mais novo`),
na linha de comando e na tela, e não com o campo que não conhece. Sem o `hefesto`, vale o de antes (a `api` e a
validação dos campos). A recusa vale ao instalar, ao atualizar e ao ligar, e não toca nas outras extensões: o
que corre nos quatro controles segue.

## O ícone e a cor da extensão

O manifesto pode escolher o glifo e a cor do cartão da extensão, numa lista fechada: `icone` é um de
`pulso`, `paleta`, `controle`, `portatil` ou `tomada` (o genérico), e `cor` é um de `pink`, `purple`, `cyan`,
`green`, `orange` ou `yellow`. Valor fora da lista recusa o manifesto; sem os campos, o cartão leva a tomada
e o roxo. A vitrine das extensões (o catálogo assinado que o Hefesto confere antes de listar) usa os mesmos
dois campos em cada entrada.

## O aviso do manifesto

O campo `aviso` (até 400 letras, opcional) é o aviso de uso da extensão: a marca que não a endossa, o jogo
comprado, a idade. A linha de comando o imprime antes de gravar e pergunta (`--sim` aceita). Na tela, o
«Instalar» grava a extensão desligada, e o primeiro clique da chave só a arma: a chave diz «Aceitar e ligar», com o
aviso antes das permissões na dica, sem abrir nada no cartão; o segundo liga. O aviso aceito fica no registro (`aviso_aceito`); a versão nova com outro aviso
volta a pedir o «sim» do ligar, e a atualização sozinha a deixa esperando o «Atualizar». O «Atualizar» do ⋮ que
traz permissão ou aviso novo deixa o ⋮ aberto já com a lista, e o próximo clique na chave é o «sim». O serviço
não abre a extensão cujo aviso ainda não teve o «sim».

A chave de uma extensão ligada diz o que o serviço fez com a extensão (o `mods-estado.json`): «Ligada» em verde quando
roda, «Ligando» e «Voltando» em amarelo, «Caiu» e «Recusada» em laranja. A dica traz o motivo e a última linha
do diário; na laranja, o caminho de volta (desligar e ligar). O canto da coluna «Agora» diz o mesmo quando a
conexão não responde. A função `instalar(…, aviso_visto=…)` recusa com
`AvisoParaVerError` antes de gravar quando o aviso visto é outro.

Cada extensão da casa mora no seu repositório, `Hefesto-Team/hefesto-mod-<nome>`, com o
`hefesto-mod.json` (o `aviso` dentro), o código, os testes (`python3 -m pytest testes`, só a biblioteca
padrão e o `pytest`), o `README.md` com o mesmo aviso, a `LICENSE` com o texto da GPL-3 (o mesmo do Hefesto), o `licenca` do manifesto em `GPL-3.0-or-later`,
a seção «Licença» do `README.md` com o mesmo identificador e os mesmos autores do Hefesto, e o `CHANGELOG.md`. A lista, com o endereço de cada uma, está no [README](../../README.md#extensões).

## O preparo da extensão

O campo `preparar` (opcional) é um comando, relativo à pasta da extensão, como o `processo.executar`: o
primeiro da lista é um arquivo da pasta ou um nome do `PATH` (`["bash", "install.sh"]`), nunca um caminho
absoluto nem `..`. É o que a extensão precisa fora do próprio código (o binário conferido, a cópia na pasta de
dados, o certificado), e é o instalador que o roda (`mods/instalador.py`, `_preparar`):

- depois de trocar o código e antes de gravar a linha do registro, ao instalar e ao atualizar;
- fora da caixa, como quem usa, nunca como root, com a entrada vazia (sem terminal, vale o padrão do
  comando), na pasta do código e com um ambiente curto: `PATH`, `LANG`, `HOME`, `USER`, `LOGNAME`, as
  `XDG_*` e o proxy da sessão, mais `HEFESTO_MOD_ID`, `HEFESTO_MOD_DADOS`, `HEFESTO_MOD_API` e
  `HEFESTO_MOD_OPCOES` (26/12/2026: o mesmo `opcoes-de-agora.json` que o processo lê; o que falta nele, ou o arquivo
  que ainda não existe, vale o `padrao` do manifesto);
- com prazo de 600 s, dez minutos (`PRAZO_DO_PREPARO_S`): passado ele, o grupo de processos que o instalador abriu
  recebe o `SIGKILL`;
- com a saída em `preparo.log`, em `<dados>/.diarios/<id>/`, onde a caixa não alcança (a da última vez, até 256 KiB).

O preparo só roda depois do «sim», e o «sim» é o «ligar». A primeira instalação, a extensão desligada e a
versão que ainda espera o «sim» do aviso ou das permissões o deixam para o «ligar», antes de a chave ligar;
só a atualização da que segue ligada o roda no `instalar`/`atualizar`. O que falha (código diferente de zero, prazo passado, comando que não existe) deixa a extensão
instalada e desligada, com o motivo na linha (`motivo_do_preparo`) e na recusa do gesto; o «ligar» seguinte o
roda de novo. A linha guarda o comando que teve o «sim» (`preparo_aceito`) e a instalação que ele preparou
(`preparada_em`, a `instalada_em` da extensão). Um `preparar` novo numa atualização sozinha é permissão nova: a
versão espera o «Atualizar» com a frase «A versão X traz um preparo novo.».

Um Hefesto anterior a este campo recusa o manifesto que o declara («O hefesto-mod.json tem o campo
«preparar», que este Hefesto não conhece.»).

### O preparo que roda de novo (26/12/2026)

O campo `preparar_de_novo` (opcional, só com o `preparar`) diz quando o Hefesto roda outra vez o mesmo comando, sem
outro nem mais permissão:

```json
"preparar": ["python3", "-I", "preparo.py"],
"preparar_de_novo": {"opcoes": ["sdl3"], "fontes": true}
```

- `opcoes`: ids de opções da própria extensão, dos tipos `ligado`, `escolha`, `cor`, `deslizante` e `numero`, nunca a
  `chave`. O preparo roda quando a pessoa troca o valor. A opção marcada vale para todo jogo: não ganha valor por jogo.
  O valor que a extensão diz em `acessorios.estado.valores` nunca roda o preparo: o dito durante um preparo dela espera
  o fim dele para virar a escolha guardada.
- `fontes`: `true` acompanha as `fontes` do `lancador.leitor` (a versão nova do jogo): a data e o tamanho de cada
  arquivo ou pasta declarados, menos o que cai nas `fontes` do processo. Espera 20 s sem mudança e o jogo fechado, e
  descansa 10 min entre uma rodada pelas fontes e a seguinte (a escolha da pessoa não espera o descanso). A
  impressão guardada é a de depois do preparo: o que ele mesmo põe ali não o chama outra vez.
- Só com a extensão ligada, com o `preparar`, o `desfazer` e as permissões iguais aos que tiveram o «sim», que já diz
  «Roda de novo quando muda: …».
- Um preparo por vez, e a mudança no meio pede só mais um. O prazo, o `preparo.log` e a falha são os de sempre: a que
  falha desliga a extensão com o motivo. O processo da extensão não reabre. Desligar, atualizar ou remover no meio para
  o preparo, que se refaz no ligar seguinte; por isso o comando precisa ser idempotente. O interrompido no meio, mesmo
  pelo computador que desligou, se refaz quando o serviço volta, ainda que a opção tenha voltado ao valor de antes.
- Enquanto roda, o `mods.agora` traz `preparando: true`, e a linha da opção marcada mostra o giratório.

O campo `desfazer` (opcional, só com o `preparar`) é a contraparte dele: um comando com as mesmas regras (um
arquivo da pasta ou um nome do `PATH`, nunca caminho absoluto nem `..`), que apaga o que o preparo pôs fora do
código e dos dados (o binário baixado, o atalho, o certificado). O `remover` o roda (`mods/instalador.py`,
`_o_desfazer_da_remocao`), pela linha de comando e pela tela, com o processo da extensão já parado e antes de apagar
o código, que é quem o traz; no mesmo ambiente do preparo e com a saída em `desfazer.log`, ao lado do `preparo.log`.
A frase do «sim» do ligar diz os dois comandos, e a linha guarda o `desfazer` que teve o «sim» (`desfazer_aceito`,
vazio no registro antigo): só esse roda, e o `desfazer` de outra versão que o «sim» não viu não roda, com a frase
«O comando de desfazer de «X» não rodou: não foi aceito.» (na linha de comando e no diário da extensão); a versão
nova que troca só o `desfazer` espera o «Atualizar», como o `preparar` novo. A extensão sai do mesmo jeito. Se falha, nada
se apaga: a extensão fica instalada e desligada, a frase diz o motivo (código, prazo ou comando que não existe), e
remover de novo tenta outra vez. O comando precisa ser idempotente: rodado de novo, sem nada a desfazer, sai 0.

## A volta dos acessórios no controle

Com o `acessorios.estado` e os gestos, o serviço devolve três coisas ao controle do gesto, sem a modificação
escrever nada:

- um toque de confirmação (`toque_de_confirmacao`, ligado se ausente): `sobe` no motor direito, fino; `desce`
  no esquerdo, grosso; `para`, dois toques longos nos dois; `sobe` com o nível já em 10, toque duplo. No
  máximo 12 por segundo por controle. Soma por 40 ms ao que o jogo pede e nunca o cala: se o jogo vibra, o
  serviço não escreve o zero do fim;
- as luzinhas medidor, por 2 s depois de cada gesto: `ceil(nível / 2)` lâmpadas, no brilho forte e sem o
  esmaecer (`0x20` do byte 43), e depois o número do jogador. Na camada do Modo acessível ficam no medidor enquanto
  a camada vale; `para` as apaga;
- o pulso da barra, só com o perfil num estilo que uma extensão declara com `pulso: true`,
  `ajustes.pulso_da_barra` ligado e a permissão `pedir:luz.pulso` (06/12/2026). O `luz.pulso` leva a cor, a `cor_quente` (a cor esquenta com o nível), o `fundo` (a fração
  do brilho no vale, de 0 a 0,5) e o `periodo_s`, que o serviço limita a 1 a 4 s: nunca mais de um ciclo por
  segundo, sempre em curva, no máximo 15 escritas por segundo. Com `ajustes.sem_pisca`, o brilho só acompanha
  o nível (10 % no 1, o brilho do perfil no 10), devagar. A recusa do motor volta como `aplicado: false` e um
  `motivo` (`sem_o_estilo_do_pulso`, `pulso_desligado`, `modo_nativo`, `o_jogo_pinta_a_barra`); a porta recusa
  com o código de «o jogo escreve» quando o jogo pinta a barra e com o de «sem permissão» sem a palavra.
  `{parar: true}` solta. Cada controle tem a sua barra. O pulso e o medidor soltam quando a modificação manda
  `ligado: false` ou a conexão cai.

## A janela da extensão (o que o manifesto declara)

A interface desenha a janela «Configurar» de cada extensão do que o `hefesto-mod.json` declara, sem
código da extensão na tela. Cada `opcoes[]` tem `id`, `rotulo`, `tipo` e, opcionais, `escolhas`, `padrao`, `grupo`,
`aparece_com`, `dica`, `unidade` e `zero`.

- **`tipo`**: `escolha` (lista em `escolhas`), `ligado`, `numero`, `cor`, `deslizante`, `jogos`, `endereco`, `por_botao`, `botao_acao`, `atalho`, `alvo`, `curva`, `livre` (ver «As ações, os aparelhos e o controle livre»), `memoria`, `nativo`, `importar` e `css` (só em extensão de tema; ver «O CSS de quem usa»). A `cor` é um
  seletor de cor da interface; o valor é `#rrggbb` em minúsculas, e um `padrao` que não seja `#rrggbb` nem
  `jogador` recusa o manifesto. O `padrao` `jogador` (desde 21/12/2026) guarda a palavra até a pessoa escolher: a
  amostra mostra a `luz_forte_do_jogador` do menor jogador da mesa (sem mesa, a do P1), e cada controle acende a sua. O `deslizante` declara `minimo`, `maximo` e `passo` (`minimo` menor que `maximo`, `passo`
  maior que zero) e o `padrao`, **obrigatório** e dentro da faixa: é a posição inicial; a janela desenha um
  `input[type=range]` com a faixa dele, e o valor guardado cai no degrau do `passo` mais perto. Os `jogos` são
  uma lista de chaves de jogo, `steam_app_<N>` ou `jogo:<id da extensão>:<chave>` (a mesma forma da
  `HEFESTO_JOGO`, desde 08/12/2026): a janela desenha uma caixa por jogo que tem perfil no Hefesto, o
  `padrao` é a lista vazia (nenhum jogo marcado) e o valor é a lista das chaves marcadas. O `endereco` é o IP
  (ou o nome do computador, ou `[IPv6]`) e a porta num campo só, `192.168.0.10:8080`; o vazio é o endereço ainda
  não escolhido. O `por_botao` dá uma forma a cada botão: `formas` declara de 1 a 16 formas,
  `{nome: [[força, segundos], …]}` (até 16 passos, força de 0 a 1, cada passo de mais de 0 até 10 s; a lista vazia
  é a forma que não toca); `botoes`, opcional, limita a janela a esses (sem ele, os 19 de `cross` a
  `touchpad_right_press`; o PS e o microfone são da casa); `padrao` é `{botão: forma}`. O valor é o objeto
  inteiro, um botão por chave: o que falta vale o `padrao`, e sem ele a primeira forma. A `escolha` de id
  `entrada_<chave>` (`l2`, `r2`, `analogico_esquerdo`, `analogico_direito`, `touchpad`, `sacudir`,
  `inclinar`) ganha o glifo da entrada e mora na mesma grade dos botões do `por_botao` vizinho: uma grade só,
  na ordem do manifesto. A `escolha` cujas `escolhas` estão todas nas `formas` de um `por_botao` da extensão (os
  efeitos) desenha a onda da forma escolhida, pelo mesmo desenho do botão, e aceita as formas do `livre`;
  «Direto» e «Suave», proporcionais à entrada, desenham a rampa reta e a curva ao quadrado.
  O `botao_acao` (desde 08/12/2026) dá uma ação do computador a cada botão: `botoes` lista de 1 a 12 botões
  do mapa (sem os analógicos e sem o PS; as três terças do touchpad declaradas juntas viram a linha «Clique do
  touchpad», que grava a mesma ação nas três); a lista de cada linha é a lista fechada do `acessivel.ligar`, nos
  grupos de «Os botões no computador», e as ações do modo (`__PRENDER_CLIQUE__`, `__AUTO_CLIQUE__`,
  `__ALTERNAR_ROLAGEM__`) só entram trazidas em `acoes_da_extensao` (até 4); `outra_tecla` põe no fim «Outra
  tecla…», que grava a `KEY_*` apertada que o teclado virtual emite; `conjuntos` é o id de uma `escolha` daqui, e
  então o `padrao` e o valor são `{conjunto: {botão: ação}}` (sem ele, `{botão: ação}`); `da_chave` é o id de um
  `ligado` daqui, que sai da lista e vira a chave no título da grade. O valor é o token, nunca o rótulo; o que
  falta vale o de fábrica (`__NADA__` no que o `padrao` não cita), e vale por jogo. Dois `botao_acao` no mesmo grupo
  ficam lado a lado: o título do que não tem `da_chave` é «Mão direita» ou «Mão esquerda», pela `mao`. A
  `escolha` com `"forma": "chips"` (até 4 escolhas de até 16 letras) desenha botões; o chip do conjunto que saiu
  do de fábrica leva o ponto e a linha, o ↺ «Voltar ao de fábrica». Toda opção pode trazer `entradas` (de 1 a 3
  botões) e `entradas_juntas`: os glifos entram no rótulo, espelhados pela `mao` (o manifesto fala pela mão
  direita, e o valor guardado não muda).
  O `atalho` (desde 08/12/2026) guarda um botão do controle e o aperto: `gestos` traz de 1 a 2 de «Aperto longo» e
  «Aperto curto», `so_o_longo` nomeia os botões que só aceitam o longo (o PS sempre: o curto faz a ação dele), e o
  `padrao` é `{botoes: [um botão], gesto}`. O clique no glifo põe o campo à espera, e o primeiro botão que desce em
  qualquer controle, do P1 ao P4, grava (lido do `apertados` do `ao_vivo`; o que já estava apertado não conta, e
  em 10 s desiste); recusa o analógico e o botão que já tem ação numa grade ligada da mesma extensão. No Modo
  Nativo a linha fica apagada e diz por quê. A extensão lê o atalho como lê as outras opções e o aplica pelo tópico
  `botoes`. Os `jogos` com `so_os_marcados` mostram só os marcados, em duas colunas (três a partir de 13), com o «· aberto» do jogo em
  cena e, com `mostra` (o id de uma opção que vale por jogo), um botão com o valor daquela opção no jogo, que leva o «Para»
  a ele; a busca embaixo acha nos jogos que os lançadores deste PC têm, com ou sem perfil, e acrescenta.
  O `alvo` (desde 08/12/2026) é a faixa «Ao vivo» de baixo, sem grupo nem valor, um só e nunca junto do `livre`, com
  `teto` (o id de um `deslizante`): a trilha dos cliques por segundo que chegam ao alvo, contados na própria janela,
  a linha tracejada no valor do `teto`, o número de agora, o alvo com a conta e o «Zerar». A conta é da tela: não
  se grava, e o tique não a zera. Com a chave do topo desligada, a faixa fica parada.
  A `curva` (desde 08/12/2026) desenha a rampa dos cliques por segundo no lugar dos deslizantes que move:
  `eixo` (uma `escolha` de duas: a primeira desenha contra o tempo, a segunda contra a força), `inicio` e `teto`
  (o par de deslizantes que não se cruza), `tempo` e `curso` (os deslizantes do eixo de cada escolha) e
  `conjuntos`, até 4 ritmos `{id: número}` dentro da faixa de cada deslizante e sem cruzar o par. A pega do começo
  grava o `inicio`; a do teto grava o `teto` e o `tempo` (ou o `curso`); o chip do ritmo grava os números dele, e o
  aceso é o ritmo cujos números são os de agora. O alto do desenho é o máximo de agora do `teto` (o `maximos` do
  estado), e o ponto de agora é o `nivel` da leitura da curva. A curva não guarda valor próprio; os deslizantes
  seguem no `opcoes.json`, e a extensão os lê como sempre.
  A `memoria` (desde 02/11/2026) é a chave «Memória» do jogo, a que o leitor da receita lê ao abrir o
  jogo: uma por manifesto, sem `padrao`, e pede `ler:jogo.memoria`. Só o Hefesto a grava, pelo clique na janela;
  a chave não vai a `opcoes.json`. Desde 20/12/2026 o jogo é o da janela, o do perfil em uso (o mesmo do título),
  e não mais o jogo em cena: a chave aparece quando o perfil em uso tem jogo, aberto ou não. No jogo com anticheat, o primeiro clique
  mostra o aviso («Aceitar e ligar», com o risco à conta na dica) e o segundo liga; vale na próxima abertura do jogo.
  O `carregador` do manifesto (opcional, desde 05/12/2026, da lista fechada `CARREGADORES_DE_MOD`, hoje só `ue4ss`,
  sem permissão nova) é o carregador de mod que o jogo recebe: o Hefesto grava o nome ao lado da chave quando a chave é
  ligada pela janela da extensão, a extensão nunca o grava, e o override (`WINEDLLOVERRIDES`) chega ao ambiente do
  jogo só com a chave ligada. O Hefesto de antes
  recusa o campo: a extensão que o declara pede no `hefesto` a versão que o traz.
  O `nativo` (desde 20/12/2026) é a chave do jogo nativo do jogo da janela: ligada, a escada de rotas do Proton
  procura o suporte próprio do jogo ao DualSense; desligada, o jogo abre sem a variável da rota e o `jogo.identidade`
  diz `dualsense_nativo: desligado`. Uma por manifesto, sem `padrao`, e pede `ler:jogo.identidade`. Como a
  `memoria`, só o Hefesto a grava (no registro da escada, nunca em `opcoes.json`), e só no jogo da Steam: o jogo
  sem appid recusa o clique sem gravar nada. A extensão que declara o `nativo` (ou publica `trilhas`) ganha a
  faixa dos selos: o `nativo` é a pílula do selo Jogo e a `memoria` sai da barra para a pílula do selo Memória;
  a pílula é a chave, e o selo sem a opção (ou o jogo sem appid) fica sem chave.
- **`lugar`** (desde 20/12/2026): `topo`, só no `deslizante` e no máximo um por manifesto: a opção sai da barra e
  mora na faixa dos selos, à direita. Recusam o manifesto o `lugar` fora do `deslizante` e dois no `topo`. O
  Hefesto de antes recusa o campo.
- **`grupo`**: o nome (até 30 letras) da aba interna em que a opção mora. Com dois ou mais grupos a janela
  desenha uma aba por grupo, na ordem em que aparecem; a opção sem grupo vai à primeira aba; com um grupo
  só, não há aba. Ao mudar uma opção a janela reabre na aba da opção. O `ligado` cujo `rotulo` é o nome do
  próprio grupo é a chave da aba: sai da lista e vira a bolinha do rótulo da aba (do título, com um grupo só),
  verde ligada e cinza desligada, e com a aba desligada as linhas da aba ficam apagadas e seguem mexíveis.
- **`aparece_com`**: `{id: valor}`, a opção só aparece quando cada outra opção do mesmo manifesto vale o que
  se pede: uma `escolha` vale um texto das próprias `escolhas` (ou um da lista, `["A", "B"]`), um `ligado` vale
  `true` ou `false`. Com duas chaves, as duas têm de valer. A opção que aponta para uma escondida também
  some. A janela a mostra no mesmo gesto em que a outra muda, sem reabrir. Esconder é só da tela: o valor
  guardado fica e segue indo à extensão em `opcoes.json`. Recusam o manifesto: o `aparece_com` vazio, o id
  que não existe, a opção que aponta para si mesma, o ciclo, o alvo que não é `escolha` nem `ligado`, o valor
  que não é escolha do alvo, o `ligado` com valor que não é `true`/`false` (o `1` não é `true`) e o `livre`
  que declara o campo.
  A chave `@presente` (desde 02/11/2026) vale um nome ou uma lista: a opção aparece quando algum deles está nos
  `presentes` do último `acessorios.estado`, e some e volta sozinha quando a extensão publica outros. Pede
  `publicar:acessorios.estado` ou `ler:acessorios.gesto`; o nome vazio ou com mais de 40 letras recusa.
  Por exemplo, o endereço que só serve quando a ligação é pela rede:
  `{"id": "servidor", "tipo": "endereco", "rotulo": "Servidor", "aparece_com": {"ligacao": "Pela rede"}}`.
  O campo entra depois da 0.9.5, com a mesma `api` 2; um Hefesto até a 0.9.5 recusa o manifesto que o
  declara, como recusa os `modos`.
- **`dica`**: a frase curta (até 120 letras) da linha, mostrada na dica; o rótulo fica só com o nome.
- **`unidade`**: até 4 letras, só no `deslizante`: o número ao lado dele a diz, também enquanto se arrasta
  (`60 %`, `5 min`).
- **`zero`**: o texto (até 24 letras) que o número do `deslizante` mostra no 0, só quando o `minimo` é 0
  (`Sem limite`). Recusam o manifesto: `unidade` ou `zero` fora do `deslizante` e o `zero` com `minimo`
  diferente de 0, com o id da opção na recusa. Por exemplo:
  `{"id": "tempo_maximo", "tipo": "deslizante", "rotulo": "Tempo máximo", "minimo": 0, "maximo": 600,
  "passo": 30, "padrao": 0, "unidade": "s", "zero": "Sem limite", "dica": "Para sozinho depois desse tempo"}`.
  Os três entram depois da 0.9.5, com a mesma `api` 2; um Hefesto até a 0.9.5 recusa o manifesto que os declara.
- **`degraus`**: só no `deslizante` e sem `unidade`: os degraus do aparelho (de 1 a 1000). O número ao lado
  mostra o degrau que o aparelho faz naquela posição (`7/20`), também enquanto se arrasta: a fração da faixa
  em `degraus`, arredondada para cima, e o degrau 1 em toda posição acima do mínimo; o 0 só no mínimo da faixa
  que começa no 0 (desde 08/12/2026: a faixa de 1 a 5 diz `1/5` no 1). A faixa anda pelo `passo`.
  Entra na mesma `api` 2; o Hefesto de antes dele recusa o manifesto pelo campo.
- **`nunca_acima_de`, `nunca_abaixo_de` e `mostra_o_maximo`** (desde 08/12/2026): só no `deslizante`. Os dois
  primeiros nomeiam outro `deslizante` da extensão, e o par nunca se cruza: gravar um que passaria do outro grava
  os dois no mesmo valor (no padrão, no jogo e no próprio do jogo que o padrão novo cruzaria; o herdado vai até a
  escolha feita), e arrastar empurra o outro. O `mostra_o_maximo` escreve o máximo de agora embaixo do fim da
  trilha. Recusam o manifesto, com o id: o par que aponta para opção que não existe ou não é `deslizante`, o par
  consigo mesmo, os dois campos na mesma outra e o padrão que já cruza. O Hefesto de antes recusa o campo.
- **`formato`**: só no `importar`, e o `importar` só com ele (sem `padrao`): `tema`, `logo`, `json` ou `arquivo`. A pessoa escolhe o
  arquivo na janela, e o Hefesto o confere antes de gravar a cópia em `<config>/mods/<id>/<opção>.importado`: o `tema`
  passa pela conferência da folha de «A extensão de tema» (só em extensão de tema), a `logo` é PNG, JPEG ou WebP conferida pelos
  bytes, até 256 KB e de 16 a 1024 px de lado (nunca SVG), e o `json` vale a qualquer extensão, até 64 KB. O `arquivo`
  (desde 26/12/2026) é o arquivo comum de qualquer extensão, até 64 KB e nunca vazio, que o Hefesto guarda como veio, sem
  conferir o conteúdo: quem o confere é a extensão, que o lê na caixa em `<opção>.importado`, ao lado do arquivo de
  `HEFESTO_MOD_OPCOES`; o Hefesto de antes recusa o manifesto pelo formato. O valor da
  opção é o nome do arquivo de origem, só para a tela; vazio é «nada importado». A linha mostra o nome, a pasta
  (trocar) e o × (tirar); importar grava só o arquivo e não muda nenhuma outra opção (fora da extensão de tema).
- **`em_uso_com`** (desde 20/12/2026): só no `importar`, um par
  `{id: valor}` de outra opção `escolha` (o valor é uma das escolhas) ou `ligado` (`true` ou `false`). Enquanto a
  outra opção não vale isso, a linha do arquivo importado mostra «Fora de uso» ao lado do nome; sem o campo, nunca.
  Recusam o manifesto: o campo fora do `importar`, mais de um par, o par consigo mesma e o alvo que não existe ou
  cujo valor não é escolha dele. O Hefesto de antes recusa o campo.
- **`herda`**: `{id de outra opção da antiga: {valor da antiga em JSON: valor daqui}}`, lido pelo `substitui` (ver «A
  extensão que substitui outra»).
- **`cartao`** (desde 16/11/2026): o nome (até 30 letras) do cartão em que a opção mora dentro da aba. As opções
  do mesmo cartão viram um cartão só, numa grade que corre em colunas, no lugar da primeira opção; a opção de
  `rotulo` igual ao nome do cartão é a linha do título, e as outras vêm embaixo. Sem essa opção, o título é o nome.
  O cartão de duas opções `ligado` ou mais, sem a linha do título, vira uma fileira de chaves acima dos cartões:
  cada opção é uma pílula com o rótulo, acesa quando ligada. Desde 16/11/2026, a pílula de opção com `canal` leva
  a trilha do que chegou àquela peça nos últimos segundos, e a opção com leitura no `leituras` do estado leva, ao
  lado do rótulo, a frase e o medidor da leitura.
  Desde 21/12/2026, fora do painel, os cartões ficam numa grade de
  colunas iguais (até cinco por fileira) e de mesma altura na fileira; a linha do título `ligado` é o interruptor no
  canto e a `deslizante` é a barra logo abaixo do nome. Até duas linhas `escolha` ou `cor` ficam no pé do cartão; com
  mais, as `ligado` viram pílulas no pé e as outras se guardam atrás de uma seta, que abre e fecha o detalhe.
- **`marca`** (desde 16/11/2026): até 12 letras, como «Terror» no efeito que só toca naquele estilo. Vale a da
  primeira opção do cartão que a declara. Desde 21/12/2026, a marca
  deixa de ser selo no cartão: os cartões se juntam por marca, cada grupo sob um título com o nome dela, e os sem marca
  vêm primeiro, sob «Todo estilo»; sem marca nenhuma na aba, não há título.
- **`canal`** (desde 16/11/2026): `haptica`, `vibracao`, `gatilho`, `luz`, `leds`, `som`, `mira`, `microfone` ou `tela`, a
  peça do controle de que a opção fala. Com o pedaço `controle` no `agora`, o ponteiro sobre a linha (ou sobre o
  cartão da linha) acende aquela peça no desenho. Os dois entram depois da 0.9.5.4, com a mesma `api` 2; o Hefesto de
  antes recusa o manifesto pelo campo. Desde 20/12/2026 o canal
  `tela` diz o sentido que lê a tela do jogo, aceso pela leitura da opção (nível acima de zero). Uma aba com um
  cartão de duas opções `ligado` ou mais com canal do que o controle sente (`haptica`, `luz` e `leds` só ele tem) e
  outro com canal do que ele escuta (`microfone`, `mira` e `tela` só ele tem) vira o painel, sem pedir ação nem
  opção de outro tipo: «O que ele escuta» à esquerda, «O que o controle sente» à direita, cada cartão ligado pela
  pílula do próprio nome, a borda em rosa enquanto a peça toca, e a escolha do que o som do jogo vibra ao pé da aba.
  Com as `trilhas` no estado, a faixa não repete quem tocou agora.
- **`desligada`** (desde 29/11/2026, só na opção `ligado` que é a chave da aba): até 30 letras, a frase da
  faixa que a aba mostra no alto enquanto essa chave está apagada, com o botão «Ligar», que faz o que o pontinho faz.
  Sem a frase, a aba desligada não ganha a faixa. O Hefesto de antes recusa o manifesto pelo campo.
- **onde ficam os valores**: a tela grava cada opção em `<config>/mods/<id>/opcoes.json`, ao lado do registro,
  um objeto `{id: valor}`, em `0600`, depois de validar contra o manifesto. Só a janela e a linha de comando gravam
  essa pasta, e só a janela lê esse arquivo; a caixa a recebe só de leitura. A extensão lê o que vale agora no arquivo
  de `HEFESTO_MOD_OPCOES`, o `opcoes-de-agora.json` da mesma pasta (abaixo, «a opção por jogo»), e o
  `ler_as_opcoes` do kit o abre. Enquanto as extensões migram, o mesmo conteúdo fica também em
  `HEFESTO_MOD_DADOS/opcoes.json`, que a janela nunca lê. Valor ausente, ou que o manifesto não aceita mais, vale o `padrao` (sem `padrao`: a
  primeira `escolha`, `false`, `0`, `#ffffff`, a lista vazia ou o endereço vazio). Link, FIFO ou arquivo acima de
  1 MiB valem como ausentes, e a recusa vai ao log (`src/hefesto_dualsense4unix/mods/leitura_da_caixa.py`). Na
  primeira leitura depois da mudança de pasta, o `opcoes.json` de cada extensão instalada vem de `<dados>/<id>`,
  uma vez só; o `meu.css` e os importados vêm só da extensão sem processo, e a que tem processo volta com o CSS
  desligado e os importados vazios.
- **a opção por jogo**: a opção de valor simples (`ligado`, `escolha`, `cor`, `deslizante`, `numero`, `endereco`) pode
  valer só num jogo, menos a `chave` da extensão. O valor próprio mora em `<config>/mods/<id>/por-jogo.json`,
  `{<chave do jogo>: {id: valor}}`, ao lado do `opcoes.json`, que segue com o padrão. O arquivo de
  `HEFESTO_MOD_OPCOES` (`<config>/mods/<id>/opcoes-de-agora.json`) e a cópia em `HEFESTO_MOD_DADOS/opcoes.json`
  trazem o que vale agora: o padrão, com o valor do jogo em cena por cima; o serviço os refaz a cada
  `jogo.identidade` e a cada gravação, e deixa o jogo em `<config>/mods/<id>/em-cena`. O jogo é o do serviço, igual
  para P1 a P4, no cabo e no rádio. Valor próprio que o manifesto não aceita mais vale o padrão, na janela e no que
  a extensão lê. Até 04/12/2026 o arquivo de `HEFESTO_MOD_OPCOES` era o `opcoes.json`, só com o padrão, e o valor
  por jogo chegava só pela cópia.
- **`agora`**: a lista do que a coluna «Agora» mostra, ao vivo, do `acessorios.estado` da extensão:
  `nivel`, `perfil`, `aparelhos`, `conexoes` e `linhas` (os pares que a extensão publica), sem repetir.
  Desde 16/11/2026, também `controle` e `clima`, o controle vivo. O `controle` é o desenho do «Mapa dos
  controles», no plástico do controle escolhido, com as peças que a extensão escreveu há pouco (1,5 s) acesas, e
  um chip por controle ligado, na cor do plástico, para escolher qual o desenho mostra. O `clima` é a curva do
  `nivel` dos últimos 30 s, com o `limiar` do estado tracejado e «Tenso» quando o agora passa dele. A peça acende
  pelo que chegou ao controle (a porta anota a escrita que passou), nunca pelo que a extensão diz. Os dois entram
  depois da 0.9.5.4, com a mesma `api` 2.
  O `agora` sem `conexoes`, `aparelhos`, `nivel` nem `clima` (desde 16/11/2026) não abre a coluna: vira a faixa do
  alto da janela, com a pílula da `situacao` (Tocando, Calado ou Esperando um jogo; sem a `situacao`, Ligada), a
  `frase` da `situacao`, os pares das `linhas` e do `perfil` e, com o `controle`, as três últimas escritas que chegaram aos controles
  (do `ao_vivo`, guardadas pela janela por 60 s), com o nome do efeito (o `efeito` da escrita; sem ele, o canal), o
  plástico e há quanto tempo; calada, a faixa não mostra as escritas, e esperando um jogo mostra o que o «Testar»
  tocou e o botão «Abrir a aba Jogar», que leva à aba Jogar.
  O `agora_em` (desde 08/12/2026) escolhe o lugar: `coluna` abre a coluna com os pedaços declarados (com `controle` e
  `linhas`, o controle vivo e os pares embaixo), `faixa` põe na faixa do alto; sem ele, vale a regra acima. Com o
  `mao` do manifesto, o controle vivo pinta o lado da mão escolhida e esmaece o outro (os lados saem da tabela de
  reflexo do Modo acessível) e acende em rosa as peças do `apertados` do controle do desenho. Com o `calada` do
  `ao_vivo`, o canto diz o modo (de `core/modos.py`: «Modo Nativo», «Steam Input») em laranja e as `linhas` ficam
  com o traço; a chave do topo não muda. A aba ligada cuja chave tem a leitura `cego` fica com a bolinha verde
  apagada («Ligado, sem agir») e as linhas apagadas, sem a faixa «Ligar». A chave do topo usa a `dica` da opção
  que é a `chave`, quando a opção a declara.
- **`abas`** (desde 16/11/2026): a ordem das abas, até 12 nomes de grupo. As abas que a lista não cita vêm depois,
  na ordem de sempre; a página própria fica por último.
- **`conexoes`** (desde 01/11/2026): o mapa `{id da conexão: {liga, escolha?}}`, até 8, que faz da coluna
  «Conexão» (o título muda) a chave de cada conexão. Pede `conexoes` no `agora`; o id tem a forma da chave de um
  lançador, `liga` é o `id` de uma opção `ligado` da própria extensão (nunca a `chave`) e `escolha` o de uma opção
  `escolha`. O clique na linha grava `liga` ao contrário, e a linha ligada fica marcada; com a conexão ligada e ao
  menos dois nomes publicados em `escolhas`, cada nome vira um botão embaixo da linha, e o clique grava aquele
  nome na `escolha`. A opção `escolha` declarada aqui aceita qualquer nome válido de conexão (até 40 letras, sem
  quebra de linha), e a caixa da opção nas abas oferece os nomes publicados. A conexão do estado que o mapa não
  declara segue só mostrando. O Hefesto de antes recusa o manifesto pelo campo.
- **`parar_tudo`**: `true` pede o botão «Parar tudo», sempre à vista: ele manda à extensão o gesto `para` (ou o
  `extensao.parar`, a quem não lê o gesto), e o nível e o perfil ficam guardados.
- **`chave`** (desde 28/10/2026): o `id` de uma opção `ligado` da própria extensão, sem `aparece_com`. A opção vira a
  chave Ligado/Desligado do topo da janela, sem texto e no lugar do «Parar tudo», e sai das abas de opções. O
  clique grava a opção na hora, como toda escolha da janela, e a janela segue gravada ao reabrir. Desligar manda o
  gesto `para`, como o «Parar tudo»; ligar só grava, e a extensão relê as opções. A extensão liga a própria chave
  pelo `chave.ligar` (desde 28/10/2026, para ligar sozinha no jogo do estilo pedido em que funciona); desligar é só da janela. Com a janela desligada, os botões de
  ação da janela (os da barra e os de cada aparelho), a chave de cada aparelho e os `controles` dele (a luz)
  ficam à vista, apagados e sem gesto. Pede `ler:acessorios.gesto` ou `publicar:acessorios.estado`. A extensão desligada publica
  `ligado: false` e só manda zero aos aparelhos até ser ligada de novo.

`agora` só vale com `ler:acessorios.gesto` ou `publicar:acessorios.estado` nas permissões, que é o retorno que
ele mostra; sem nenhuma das duas o manifesto é recusado. O `parar_tudo` não pede permissão. A janela os pede ao serviço por dois métodos do IPC da interface (o
`ipc.sock`, não esta porta):

- `mods.agora {mod}` devolve o último `acessorios.estado` daquela extensão, `{mod, ligado, nivel, perfil,
  aparelhos, conexoes, ajustes}`, mais `ao_vivo` (com a extensão conectada), `linhas`, `presentes`, `limiar`, `trilhas` e <!-- noqa-acento: chave do estado -->
  `jogo` (o jogo em cena) quando os há, e `preparando: true` enquanto o preparo roda de novo (26/12/2026). O `ao_vivo` (desde 16/11/2026) é `{controles: [{jogador, cor, apertados?}], escritas: [{canal,
  controle, ha_ms, todos?, efeito?}]}`: os controles ligados, com o nome do plástico, e a última escrita de cada canal em
  cada controle nos últimos 2 s (há quantos milissegundos), sem o `uniq`. O `controle` é o lugar do controle na
  lista `controles`, e nulo quando a escrita foi a um controle fora da lista (o de fora, que não tem o desenho do
  DualSense): essa não acende o desenho. `todos` marca a escrita a todos os controles, que acende em qualquer um.
  O `apertados` (desde 08/12/2026) traz os botões de `core/acoes_de_botao.BOTOES` que desceram naquele controle desde
  a última leitura, e sai quando nenhum desceu: o `mods.agora` marca a janela aberta por 2 s, e enquanto a marca vale
  o tique lê os botões de todo controle, do P1 ao P4, no cabo e no rádio, mesmo sem extensão que assine `botoes`.
  O `calada` (desde 08/12/2026) traz o modo do serviço (`nativo`, `steam_input`) depois de uma recusa
  `CODE_O_JOGO_ESCREVE` com o `modo`, enquanto todo controle ligado segue num modo que cala a extensão; com um
  controle num modo que fala, sai.
  Só entra a escrita que passou: a recusada e a coberta por um pedido mais forte, não. A porta guarda só a última
  escrita de cada canal, de no máximo 4 controles (o quinto tira o que escreveu há mais tempo) e mais a de todos,
  e esquece tudo quando a extensão publica `ligado: false` ou fecha a última conexão. O `efeito` (desde 29/11/2026) é o
  nome que a extensão deu à escrita no próprio pedido (`efeito`, um texto de até 30 letras, numa linha), na `luz.set`,
  `vibracao.set`, `gatilho.set`, `haptica.tocar`, `som.tocar`, `leds.set` e `luz_do_mic.set` <!-- ref-externa: método da porta das extensões, não do daemon -->: a porta o guarda com a escrita que passou
  e o entrega no `ao_vivo`; o que não serve se ignora, e a escrita vale do mesmo jeito. A escrita sem o `efeito` apaga o
  da anterior no mesmo canal e controle. Sem conexão viva da extensão, ou quando a conexão cai, volta o estado vazio (`ligado: false`), e a <!-- noqa-acento: chave do estado -->
  coluna mostra cada pedaço vazio, sem número. Com o `ligado: false` da própria extensão (o «Parar tudo»), o nível
  e o perfil ficam vazios e as conexões e os aparelhos seguem como a extensão os publicou, na janela e na aba Conexões. A janela pergunta no máximo duas vezes por segundo, fora do tique,
  e desenha só os pedaços do `agora`;
- `mods.parar_tudo {mod}` publica `acessorios.gesto` com `gesto: "para"`, `uniq` e `jogador` nulos e
  `mod: <id>`: só aquela extensão o recebe (as outras com `ler:acessorios.gesto` não), nenhum controle dá o
  toque de confirmação, e o serviço confere o «parar curto» só da extensão. Volta `{parado}`, falso quando a extensão não
  está conectada: o botão então recusa dizendo que a extensão não está rodando, em vez de piscar o «enviado». Com a
  `chave`, a opção da extensão é gravada desligada antes do gesto, também quando a extensão não está conectada. Recusa
  (`-32003`, com a frase) a extensão que não está instalada ou cujo manifesto não declara `parar_tudo` nem a
  `chave`.

### As ações, os aparelhos e o controle livre

Três peças fazem a janela AGIR em vez de só mostrar. As três pedem `publicar:acessorios.estado` (ou
`ler:acessorios.gesto`): a resposta da extensão é o estado que a extensão devolve, e é ele que tira o «Em curso».

- **`acoes`**: até 8 botões, `[{id, rotulo, grupo?, icone?, responde?, cartao?, pedida?, copia?, dica?}]`. O `id` é chave (até 32 letras minúsculas, números,
  hífen e sublinhado), o `rotulo` tem até 30 letras, o `grupo` é a aba em que o botão mora (sem ele, a primeira) e o `icone`
  é `procurar`, `testar`, `esquecer`, `ligar` ou `atualizar`. Id repetido recusa o manifesto. Com `responde: true`
  (desde 16/11/2026, também nas `aparelhos_acoes`), o clique espera a resposta da extensão (ver `mods.acao` abaixo).
  O `cartao` (desde 16/11/2026, até 30 letras) põe o botão no pé do cartão de opções de mesmo nome, na aba do
  `grupo`, e não na barra da aba; o cartão que não aparece leva o botão junto, e o cartão de chaves que tem botão
  nunca vira a fileira de chaves. O `cartao` que nenhuma opção declara recusa o manifesto. A ação dos aparelhos não o declara.
  Desde 21/12/2026, o botão de cartão com `icone` é só o ícone, no
  canto do título, com o `rotulo` no nome acessível e a `dica` (ou a frase da resposta) no texto do ponteiro.
  Desde 20/11/2026, a ação pode levar `dica` (até 120 letras, o texto do ponteiro sobre o botão) e `pedida: true`: o
  botão só aparece quando o `acoes` do estado nomeia a ação, com o texto dele ao lado. A `pedida` mora na barra da
  aba: com `cartao`, ou numa ação dos aparelhos, recusa o manifesto. Entram na mesma `api` 2; o Hefesto de antes
  recusa o manifesto pelo campo. Desde 05/12/2026, a ação `pedida` pode levar `copia: true`: o clique põe na área de
  transferência o texto que o `acoes` do estado dá àquela ação (o mesmo que aparece ao lado do botão), sem mandar
  nada à extensão, que na caixa não alcança a área de transferência; sem texto, o botão diz que não há o que copiar.
  A dica de fábrica do botão diz que ele copia. O `copia` fora de uma `pedida`, ou com `responde`, recusa o manifesto.
  O texto se copia cru e inteiro, ou não se copia: com caractere de controle ou de formato (as categorias Unicode Cc e
  Cf: quebra de linha, retorno, tabulação, ESC, bidi, largura zero), com separador de linha ou de parágrafo (Zl, Zp),
  com surrogate solto, uso privado ou ponto não atribuído (Cs, Co, Cn) ou com mais de 512 caracteres, o botão fica
  apagado com a razão na dica e o clique recusa; o clique numa ação sem `copia` no manifesto também recusa. O espaço
  duro e o acento combinado se copiam.
- **`aparelhos_acoes`**: `{grupo?, acoes: [{id, rotulo, icone?}]}` (de 1 a 6 ações), as ações de cada aparelho que a extensão
  devolve em `acessorios.estado` com `id`. A ação `ligar` é a chave do cartão (o clique pede o contrário do
  `ligado` de agora); as outras são botões. A ação do aparelho não declara `grupo`, porque mora no cartão. Com
  `grupo`, a lista mora naquela aba, um cartão por aparelho; sem ele, na coluna «Agora», uma linha por aparelho,
  e então o `agora` tem de listar `aparelhos`, senão o manifesto é recusado. O aparelho sem `id` aparece como
  antes, sem chave nem botão. Desde 25/11/2026, `aparelhos_acoes` aceita a `barra`, com `id`, `rotulo`, `minimo`,
  `maximo`, `passo`, `degraus` e `dica` (os dois últimos opcionais), uma barra por aparelho (o `id` é chave e não repete o de uma ação; o `rotulo` tem até
  20 letras; a faixa em ordem; o `passo` acima de zero; os `degraus`, de 1 a 1000, dão o número ao lado, como
  `16/20`). A barra mora no cartão, numa linha própria logo abaixo do nome, com a largura do cartão, e pede o
  `grupo` (sem o grupo, recusa o manifesto). O valor de cada aparelho vem no `barra` do aparelho no
  `acessorios.estado` (um número, só no aparelho com `id`; outra coisa recusa o estado), e o aparelho sem o
  valor não ganha a barra. Arrastar e soltar chegam como `extensao.acao` (abaixo); a janela mostra o valor pedido até o estado seguinte, e então o que a extensão
  publicou. Entra na mesma `api` 2; o Hefesto de antes recusa o manifesto pelo campo.
- **o tipo `livre`** de `opcoes[]`, um só por manifesto: o controle ao vivo, uma faixa fixa no pé da janela,
  com o rastro dos últimos 10 s. Arrastar manda `extensao.livre`; «Gravar» guarda o arrastar como uma forma
  `[[força, segundos], …]` (até 16 passos, 160 s); o valor da opção são as formas gravadas, `{nome: passos}`,
  até 16, e o `padrao`, opcional, tem a mesma forma. As formas do `livre` entram nas `formas` das opções
  `por_botao` e na lista da escolha dos efeitos da MESMA extensão: um botão ou uma entrada pode tocar
  «Meu 1», e a forma esquecida devolve o botão e a entrada ao padrão. A
  forma de uma extensão nunca aparece na janela de outra, e a escolha na janela de outra a recusa.
  A opção `livre` aceita `modos: true`. Com ele, `extensao.livre` e `mods.livre` levam `modo`, um de
  `"soltar"`, `"segurar"` e `"repetir"` (`"soltar"` por padrão). Sem `modos`, o campo não vai. A faixa ganha os
  três botões do que a barra faz ao soltar: «Soltar» volta a zero, «Segurar» fica onde parou e «Repetir» toca
  em laço o trecho do último arrastar (o trecho de menos de 0,1 s fica, como no «Segurar»). O modo escolhido
  vai a `opcoes.json` na chave `<id>:modo` no clique, e vale na hora: depois de um arrastar, a troca manda
  um soltar com o valor de agora e o modo novo. A janela não tem Guardar nem Cancelar (desde 28/10/2026): toda
  escolha grava no gesto, e o X (e o Esc) fecha; ao fechar ou reabrir, um soltar com o modo guardado sai só
  quando o vivo difere dele; a extensão fora da porta volta lendo o guardado. Na
  troca, o soltar que o serviço recusa (ou que volta `{enviado: false}`) devolve a barra e o botão ao modo de
  antes; o botão pisca e a frase vai ao diário. `modos` fora do `livre` recusa o manifesto.
- **`aparelhos_controles`**: `{grupo}`, a aba em que moram os `controles` que cada aparelho declara no
  `acessorios.estado`. O aparelho com `controles` tem `id`, e leva até 6 deles, `{id, tipo, valor, opcoes?, rotulo?, <!-- noqa-acento: chave do estado -->
  dica?, icone?}`, com ids sem repetição e nenhum igual ao de uma das `aparelhos_acoes` (o clique dos dois chega como a
  mesma `extensao.acao`, com `acao` e `alvo`, e a porta recusa o estado dizendo o id). O `tipo` é `chave` (`valor` verdadeiro ou falso), `paleta` (`opcoes` = <!-- noqa-acento: chave do estado -->
  `[{id, cor, rotulo?}]`, a `cor` em `#rrggbb` ou uma lista de até 3 cores, desenhada como um ponto em fatias; o
  `rotulo` é a dica do ponto) ou `escolha` (`opcoes` = `[{id, rotulo}]`); a paleta e a escolha levam de 1 a 16
  opções, e o `valor` das duas é o `id` de uma opção ou `null`. O `rotulo` (até 30 letras) nomeia a linha do controle
  (a paleta sem ele diz «Cor») e a `dica` (até 120) é a dica dele. O `icone` (só `lampada`, por ora) é o glifo do
  que a chave controla, desenhado antes da chave: é o que a separa da que liga o aparelho; sem ele, a chave leva o
  `rotulo` escrito. A janela desenha naquela aba um cartão por
  aparelho com `controles`: a primeira chave no topo, ao lado do nome, e uma linha por controle embaixo, a paleta
  com as cores de um ponto numa fileira e as de duas ou três noutra. O aparelho sem `controles` não ganha cartão;
  a aba existe sempre que o manifesto a declara e, sem aparelho com controle, mostra a linha vazia. Como em toda a
  janela, o aparelho com `ligado` falso ou `estado` diferente de `ligado` aparece apagado. O cartão mostra o `valor` do estado: o clique pede, e o valor novo
  só aparece quando a extensão o devolve. Um controle torto recusa o estado inteiro, com a frase.
- **O deslizante do aparelho, a cor do plástico e o cartão sem «Desligado»** (21/12/2026). O controle do aparelho pode ser também `deslizante`, com
  `minimo`, `maximo` e `passo` no lugar de `opcoes` (`minimo` menor que `maximo`, `passo` positivo que divide a
  faixa em até 21 valores) e a `unidade` opcional (até 4 letras, escrita ao lado do número). O `valor` é um número
  na faixa, ou `null`, e a porta o leva ao degrau mais perto; os degraus saem publicados como `opcoes` (`id` = o
  número escrito, `"25"`), e o pedido do deslizante é o `id` do degrau, na mesma conferência da escolha. A janela
  desenha uma faixa por deslizante, na linha inteira do cartão, com o número ao lado; o arrastar só mexe no
  número, e o pedido sai uma vez, ao soltar. O aparelho pode dizer o `jogador` (1 a 4, ou `null`): com ele, o
  cartão da aba dos controles ganha a borda da esquerda e o ícone na cor do plástico do controle do mesmo jogador
  (a cor que o serviço lê do modelo), e sem ele, ou sem a cor, fica na cor de sempre. Na aba dos controles, o
  cartão com a chave na cabeça não escreve «Desligado»: a chave e o cartão apagado já o dizem.

A extensão recebe estes como eventos (`{"method": "evento", "params": {"topico", "nome", "uniq": null,
"dados"}}`), só a extensão, sem assinar tópico nenhum:

- `extensao.acao` com `dados: {mod, acao, alvo, valor?}`: `alvo` é o `id` do aparelho (ou `null` nas `acoes` da
  janela) e `valor` vem só na chave `ligar` (`true` liga) e nos `controles` do aparelho: a `acao` é o `id` do
  controle, e o `valor`, o pedido (a chave, `true` ou `false`; a paleta e a escolha, o `id` da opção; o
  deslizante, o `id` do degrau, como `"75"`). Na ação
  com `responde: true`, os `dados` levam também o `id` da vez, e a extensão responde por
  `extensao.resposta {para: id, dados}`, em até 1 s e uma vez só, como na página. Na `barra` dos aparelhos, a
  `acao` é o `id` da barra, o `valor` é o número da faixa e `soltou` diz se é o soltar (grava) ou o arrastar (vale
  na hora, sem gravar); o arrastar sai no compasso de 20 por segundo, e o soltar sai na hora, por último;
- `extensao.livre` com `dados: {mod, id, valor (0 a 1), soltou, modo?}`: no máximo 20 por segundo. O primeiro
  arrastar abre um compasso de 50 ms e ao fim dele sai o valor mais novo; o soltar (`soltou: true`) sai na hora,
  fora do compasso, e leva o valor final. `modo` vem só no `livre` com `modos`, e diz o que fazer ao soltar;
- `extensao.opcao` com `dados: {mod, id, valor}`: o arrastar de um `deslizante` da janela, com o valor na faixa
  dele, no mesmo compasso de 20 por segundo. Não grava: o soltar grava no `opcoes.json`, e a extensão aplica o
  valor ao vivo até ler o arquivo de novo;
- `extensao.gesto` com `dados: {mod, jogador, transporte}`: o aperto do gesto do PS que quem usa ligou ao ato da
  extensão («O gesto da extensão»), só com a permissão `gesto`. `jogador` é o número de quem fez o gesto (1 a 4,
  `null` sem saber) e `transporte` o `usb` ou `bt`.

A janela os pede ao serviço por `mods.acao {mod, acao, alvo?, valor?, soltou?}` (volta `{enviada}`; `soltou` só
na `barra`, com o `valor` dentro da faixa declarada) e
`mods.livre {mod, id, valor, soltou, modo?}` (volta `{enviado}`; `modo` só no `livre` com `modos`, e sem ele
vale `"soltar"`) e `mods.opcao {mod, id, valor}` (volta `{enviado}`); os três voltam falso quando a extensão não está
conectada, e a janela recusa dizendo que a extensão não está rodando. O serviço recusa (`-32003`, com a frase) a ação
que o manifesto não declara ali (nos aparelhos com `alvo`, na janela sem ele), o controle que o aparelho `alvo`
não publicou no último estado (ou de um manifesto sem `aparelhos_controles`), o `valor` fora do tipo do
controle, o `livre` de outro `id`, o `deslizante` que o manifesto não declara ou o valor fora da faixa dele, o `modo` de um `livre` sem `modos` e o `modo` fora dos três. O botão
diz «Em curso» até a extensão devolver um `acessorios.estado` novo: cada estado guardado ganha um `serie`, que
`mods.agora` devolve e que sobe a cada estado; sem estado novo em 5 s, o botão volta.

Na ação com `responde: true`, o `mods.acao` espera a `extensao.resposta` por até 1 s e volta
`{enviada, respondeu, resposta}`: `respondeu` falso, e `resposta` nula, quando a extensão não respondeu a tempo (o
pedido saiu do mesmo jeito); sem `responde`, nada espera e a volta segue `{enviada}`. A resposta de um «Testar» que
toca nos controles tem esta forma, para a janela dizer onde tocou: `{controles: [{uniq, nome, tocou, motivo}]}`, um
item por controle tentado, com `nome` o plástico (a janela fala por ele e nunca pelo `uniq`), `tocou` verdadeiro ou
falso e `motivo` (até 120 letras, ou `null` quando tocou) a frase da recusa que a porta devolveu, como «no Modo
Nativo o jogo fala direto com o controle». A janela mostra a frase ao lado do botão («Tocou no Cosmic Red.», ou
«Não tocou no White: …»), e «A extensão não respondeu a tempo.» quando `respondeu` é falso. O teto do `mods.acao` na
ponte da janela é esse prazo da porta (`PRAZO_DA_RESPOSTA_S`, lido do módulo da porta) mais meio segundo.

### A página da extensão

`pagina` traz uma página própria numa área da altura declarada. Na janela com abas, a página é a última aba; na janela
sem abas, fica abaixo das opções:

```json
"pagina": {"arquivo": "estudio/pagina.html", "rotulo": "Estúdio", "altura_max": 320}
```

- `arquivo` é um `.html` (ou `.htm`) dentro da pasta do código, em UTF-8 e até 1 MB; caminho absoluto, `..`, link
  que sai da pasta e arquivo que não é HTML recusam o manifesto. `rotulo` (até 40 letras) é o nome da aba e a dica
  da área; `altura_max` vai de 80 a 720 pixels, e a área tem essa altura fixa, sem rolagem.
- A página roda num `iframe` com `sandbox="allow-scripts"` (origem opaca: sem acesso ao DOM, aos cookies nem ao
  armazenamento do Hefesto) e com a CSP `default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline';
  img-src data:; font-src data:; media-src data:; form-action 'none'; base-uri 'none'`: sem rede, sem `fetch` e sem
  arquivo de fora. Script, estilo, imagem e fonte vão dentro do próprio HTML. O `srcdoc` herda também a CSP do
  documento de cima (`monta.csp_da_pagina`), e a que vale é a soma das duas: o `script-src-attr` de cima só deixa
  passar, por hash, os manipuladores que a página da janela traz, então o atributo `on…` escrito no HTML da extensão
  (`onclick=`, `onerror=`, `oninput=`) não roda. A página liga os eventos pelo script, com `addEventListener` ou
  `elemento.onclick = …`, que rodam. O `media-src data:` cai por herança no papel (a de cima não o tem); a mídia do
  `srcdoc` não foi medida e fica só dita. A CSP não cobre a navegação, e a
  janela (`decidir_a_politica` em `interface/janela.py`) só deixa qualquer quadro ir a `about:srcdoc`, a
  `about:blank` e aos arquivos da pasta das páginas, pelo caminho resolvido: `location`, `meta refresh`, âncora,
  formulário, `window.open` e outro `file://` não saem do lugar.
- A página recebe as cores da casa como variáveis CSS (`--app-bg`, `--panel`, `--elevated`, `--fg`, `--texto-suave`,
  `--texto-mudo`, `--comment`, `--linha`, `--border-sutil`, `--border-forte`, `--sel-bg`, `--purple`, `--pink`,
  `--cyan`, `--green`, `--orange`, `--red`, `--yellow`, `--fundo-da-pagina`) e o tema de agora em
  `document.documentElement.dataset.tema` (`escuro` ou `claro`), de novo a cada troca de tema.
- A página fala só com a própria extensão: `window.hefesto.enviar(dados)` devolve uma `Promise` com a resposta.
  `dados` é qualquer valor JSON até 64 000 bytes, medidos no `json.dumps` padrão do Python (o escape ASCII e os
  espaços dos separadores: a forma mais larga que a linha até o serviço leva), e passam até 30 mensagens por segundo
  por extensão. Sem resposta em 1 s, a `Promise` falha com a frase; acima do teto, também.
- A ponte da janela só aceita a mensagem que leva o selo do quadro de cima, sorteado a cada abertura: o que a
  página manda direto pela ponte da janela é recusado como gesto forjado.

A extensão recebe a mensagem como o evento `extensao.mensagem` com `dados: {mod, id, dados}`, e responde pelo método
`extensao.resposta {para: id, dados}` (volta `{entregue: true}`), em até 1 s e uma vez só. A resposta segue o mesmo
teto de 64 000 bytes; `para` que não é de uma mensagem desta extensão, ou que já foi respondida ou venceu, recusa com
`-32003`. A janela pede ao serviço por `mods.mensagem {mod, dados}`, que volta `{enviada, respondeu, resposta}`
(`enviada` falso sem a extensão na porta) ou `{recusa}` com a frase, quando o teto ou o ritmo recusam; a extensão sem
`pagina` no manifesto recusa (`-32003`).

## As portas da caixa com rede (o que o manifesto declara)

Com `rede:local` ou `rede:internet` e com o `pasta` na máquina, a caixa tem um espaço de rede próprio: a internet e a
rede da casa respondem, e do `127.0.0.1` da máquina só as portas que o manifesto declara.

```json
"portas": {"da_casa": [{"porta": 12345, "nome": "o servidor de aparelhos deste PC"}],
           "para_a_casa": [{"porta": 20010, "nome": "a ponte que os jogos usam"},
                           {"porta": 30010, "nome": "a ponte que os jogos usam"}]}
```

| campo | forma |
| --- | --- |
| `da_casa` | o serviço da máquina que a extensão alcança no `127.0.0.1` de dentro, até 8 |
| `para_a_casa` | a porta que a extensão escuta no `127.0.0.1` de dentro e os programas da máquina alcançam no `127.0.0.1` da máquina (nunca na rede), de 1024 a 65535, até 8 |
| `porta` | inteiro de 1 a 65535 |
| `nome` | o que a porta é, até 60 caracteres, numa linha: o «sim» lista as portas por ele |
| `udp` | `true` para UDP; sem ele, TCP. A mesma porta nos dois protocolos são duas entradas |

A mesma porta (e protocolo) não se repete, e `portas` sem rede recusa o manifesto. A ponte que outro programa da
máquina já escuta fica de fora, e a extensão abre assim mesmo. Sem o `pasta`, a caixa com rede fica no espaço de rede da
casa, e o «sim» diz que a rede inclui os serviços deste PC.

Desde 05/12/2026, `rede:maquina` é o menor alcance com rede: com o `pasta`, a caixa tira toda rota de fora (IPv4 e
IPv6) e não põe nenhuma de volta, e sobram o loopback da caixa e as `portas` declaradas, nos dois sentidos; o DNS não entra.
O endereço de fora, da rede da casa ou da internet, cai na hora sem rota. Sem o `pasta`, ou sem o `ip` dentro dele, a
caixa da `rede:maquina` fica sem rede nenhuma (a sem o `ip` não liga), e o «sim» não promete rede.

## O Bluetooth da extensão

Com a permissão `bluetooth`, a extensão na caixa não recebe o `/run/dbus` nem o barramento do sistema (desde
25/11/2026). O supervisor abre, para cada uma, um `xdg-dbus-proxy` com o `FILTRO_DO_BLUEZ`
(`src/hefesto_dualsense4unix/integrations/bluez_dbus.py`), monta o soquete dele dentro da caixa em
`/run/dbus/system_bus_socket` e põe a `DBUS_SYSTEM_BUS_ADDRESS=unix:path=/run/dbus/system_bus_socket` no ambiente
(`src/hefesto_dualsense4unix/mods/supervisor.py`). Dentro da caixa o `/var/run` não existe: o cliente que ignora a
variável não acha o barramento. O proxy filtra:

- **Passa:** só o serviço `org.bluez`: a leitura dos objetos e das propriedades (`GetManagedObjects`, `Get`, `GetAll`,
  `Introspect`), a descoberta (`SetDiscoveryFilter`, `StartDiscovery`, `StopDiscovery`), o `Connect` e o `Disconnect` do
  aparelho, a leitura, a escrita e as notificações do GATT (característica e descritor, com `AcquireNotify` e
  `AcquireWrite`) e os sinais do `/org/bluez`.
- **Barrado:** o `RemoveDevice`, o `Set`, o `Pair`, qualquer outro método e qualquer outro serviço do barramento.

Sem o `xdg-dbus-proxy` na máquina a extensão com `bluetooth` não abre, e o estado diz «Falta o xdg-dbus-proxy». A
extensão sem `bluetooth` não vê o `/sys/class/bluetooth` nem o proxy.

## Os aparelhos da caixa (o que o manifesto declara)

Com a permissão `aparelhos`, a caixa fica com o `/dev` mínimo do `bwrap` e recebe só os nós dos aparelhos que o
manifesto declara, ligados agora: o `uinput`, o `uhid`, o `input/`, o controle e o teclado nunca entram.

```json
"aparelhos": [{"classe": "hidraw", "vid": "1a86", "pid": "e429", "nome": "o adaptador USB"}]
```

| campo | forma |
| --- | --- |
| `classe` | `hidraw` (o `/dev/hidrawN` do aparelho, no USB ou no Bluetooth), `tty` (a serial USB) ou `usb` (o `/dev/bus/usb/BBB/DDD`) |
| `vid`, `pid` | quatro dígitos hexadecimais minúsculos |
| `nome` | o que o aparelho é, até 60 caracteres, numa linha: o «sim» lista os aparelhos por ele |
| `pela_porta` | `true`: o nó nunca entra na caixa, e a extensão o pede pelo `aparelho.abrir`; padrão `false` |

Até 8, sem repetir classe e VID:PID; a lista sem a permissão recusa o manifesto, e a permissão sem a lista não abre
aparelho nenhum. A marca de um controle que o Hefesto gerencia (Sony, Nintendo, Microsoft, 8BitDo, HORI, PowerA,
Valve) recusa o manifesto, e o nó de teclado, mouse ou controle nunca casa: o `hidraw` cujo descritor HID tem uma
coleção de aplicação de teclado, mouse, ponteiro, joystick ou gamepad (ou que não se lê) e o `usb` cru com uma
interface HID ficam fora da caixa e da porta.

O «sim» é por aparelho: cada um é uma linha (`aparelho:<classe>:<vid>:<pid>`) com o rótulo do autor e, ao lado, a
classe, o VID:PID e o nome que o próprio aparelho ligado dá. O registro guarda os aceitos (`aparelhos_aceitos`), e a
caixa e o `aparelho.abrir` conferem contra eles, nunca contra o manifesto de agora: a versão que pede aparelho novo
desliga até o «sim» de novo. O «sim» de `aparelhos` gravado antes da lista ganha, uma vez só, os aparelhos do
manifesto instalado na hora em que o serviço o lê. O aparelho declarado sem `pela_porta` que entra depois da abertura (duas voltas da vigia, cerca de
2 s) reabre a caixa, uma vez por minuto no máximo: o nó novo que aparece de novo dentro do minuto não reabre mais, e
o diário diz `mods_aparelho_em_laco`. O que sai e volta com o mesmo nó segue aberto.

### O nó pela porta

O aparelho que reinicia e volta com outro nó (o adaptador `1a86:e429`, depois do `RESET;`) se declara com
`pela_porta`: a caixa não o monta e não reabre por ele. A extensão abre uma conexão nova na porta e manda, como
primeira e única palavra, `aparelho.abrir` com a ficha e o nome do nó que o `/sys` mostra (`hidraw7`). A cada
pedido o serviço confere, de novo:

- a ficha e o processo, como no `mod.ola`, e que a execução que pede é a que está de pé;
- no registro de agora, que a extensão está ligada e que a permissão `aparelhos` tem o «sim»;
- até 4 pedidos por segundo por extensão; acima disso, `-32014`;
- que o nome é só o nome do nó (sem `/`, sem `..`) e está na pasta `hidraw` ou `tty` do `/sys`, com o VID:PID de um
  aparelho declarado, ligado agora: a classe vem do `/sys`, nunca do nome, e o `usb` cru não sai pela porta;
- que o nó abre sem seguir link (`O_NOFOLLOW`, com `O_CLOEXEC`, leitura e escrita, sem bloquear) e é o dispositivo de
  caractere com o número que o `/sys` dá a ele.

A resposta `{no}` leva o descritor junto, e a conexão fecha: uma conexão, um descritor. A extensão lê a resposta com
`recvmsg` e o `MSG_CMSG_CLOEXEC` (o `socket.recv_fds` do Python não repassa o flag). O nó novo depois de uma queda
se pede de novo, com o nome novo. A recusa do nó vem com `-32003`; a extensão sem aparelho declarado, com `-32010`.
Depois do `mod.ola`, o `aparelho.abrir` é método desconhecido: o descritor só viaja na conexão própria. A extensão
que declara o aparelho sem `pela_porta` segue com o nó montado na caixa, como antes.

## O modo de aba (o que o manifesto declara)

`modos_de_aba` traz no máximo um modo por extensão, irmão do «Modo automático» nas abas que ele lista:

```json
"modos_de_aba": [{"id": "fundo", "rotulo": "Modo da extensão", "dica": "A extensão governa a seção.",
                  "abas": ["02", "03", "04", "05", "10"]}]
```

| campo | forma |
| --- | --- |
| `id` | minúsculas, dígitos, `-` e `_`, até 32 |
| `rotulo` | o texto do botão, até 20 caracteres |
| `dica` | a dica do botão, até 120 caracteres |
| `abas` | `02` (Controles), `03` (Gatilhos), `04` (Iluminação), `05` (Vibração) e `10` (Perfis, o perfil inteiro), sem repetir |

Só a extensão instalada e ligada traz o botão; sem extensão assim, a página não tem botão nenhum. O perfil guarda
`extensao:<id da extensão>` no modo da seção (controles, gatilhos, luz ou vibração), e o botão de Perfis grava
as quatro. O modo aceso e o automático se excluem, e o clique no aceso volta ao
personalizado. Com a extensão conectada à porta, o efeito fixo da seção (o gatilho, a luz) fica de fora; quando a extensão
cai, o efeito volta no mesmo tique. Desligada ou desinstalada, a aba mostra o personalizado e o perfil guarda o
pedido. O que a extensão escreve na seção passa pela porta, como qualquer escrita (`escrever:<canal>`); o tópico
`modo.aba` diz onde o modo da extensão vale.

Quem escreve em cada seção se decide por controle e por canal (`SECAO_DO_CANAL`), igual no cabo e no rádio, de P1 a
P4, nos modos DualSense, Xbox e mouse e teclado:

| a seção daquele controle | a extensão que declara modo de aba | a que não declara, ligada na Experimental |
| --- | --- | --- |
| em Automático ou em Personalizado | não escreve (`-32013`, «não está no modo da extensão») | escreve |
| com a pílula dela | escreve | não tem pílula |
| com a pílula de outra extensão conectada | não escreve (`-32013`, «está no modo de outra extensão») | não escreve (a mesma recusa) |
| com o jogo mais forte no canal | não escreve (`-32011`) | não escreve (`-32011`) |

Quando a extensão solta o canal, é desligada ou cai, ou quando a seção passa à pílula de outra, o aparelho volta ao que
a seção mostra. O efeito de luz do perfil espera enquanto a extensão segura a barra com o `luz.set` e volta quando ela
solta. Desde 25/12/2026, com o `leds.set` esperam só as luzes de jogador do efeito, e a barra segue animada. A pílula de
uma extensão desligada ou fora da porta vale como Personalizado. O Modo Nativo e o Steam Input decidem antes, como em «O
mais forte». 24/12/2026: a regra de 14/12 (a seção cala a extensão) vale para a extensão que declara modo de aba; a que
não declara escreve quando está ligada na Experimental.

## O gesto da extensão (o que o manifesto declara)

Desde 05/12/2026, a extensão com processo e a permissão `gesto`
declara um ato só, que aparece na lista de cada gesto do PS da aba Navegação, num grupo com o nome da extensão:

```json
"permissoes": ["gesto"],
"gesto": {"rotulo": "Acender a luz"}
```

O `rotulo` é uma linha de até 30 caracteres, imprimível e sem marcação (`<` e `>` recusam o manifesto). O bloco e a
permissão andam juntos, e o bloco pede o `processo`: o aperto chega pela porta. O ato não tem combo de fábrica:
quem usa o liga ao gesto que quiser, na tabela dos gestos da máquina (`maquina.json`, `faz: "extensao:<id>"`), e a
extensão não escolhe combo nem toma o de fábrica. O gesto feito em qualquer controle, de P1 a P4, no cabo ou no
rádio, nos modos DualSense, Xbox e mouse e teclado, chega como `extensao.gesto` (abaixo), com o jogador e o
transporte de quem o fez; no Modo Nativo ele espera, como os outros atos do gesto. Com a
extensão desligada ou removida, o ato sai da lista e o gesto que o fazia mostra e faz «— Nada —».

## Os estilos que a extensão pede

O campo `estilos` declara inteiros os estilos de jogo que a extensão traz (06/12/2026): `chave`, `rotulo`, `cor` (a família da luz), `brilho`,
`gatilho` (um dos do catálogo), `vibracao`, `porque`, `sem_timbre` (o rumble sem timbre), `pulso` (libera o
`luz.pulso`) e, se quiser, `botoes` (o molde do Mapa do controle). Instalada, a extensão põe o estilo no catálogo;
ligada, ele aparece onde se escolhe o estilo do perfil (Perfis, Navegação, o Mapa do controle); desligada, não
aparece, e o perfil que já guardou o estilo segue mostrando-o. Sem a extensão instalada, o perfil guarda a chave e o
estilo fica vazio. A chave ou o rótulo do catálogo, o gatilho fora da lista, a cor que não separa quatro jogadores, os
botões que um perfil não aceita, o repetido e o estilo só pela chave recusam o manifesto com a frase. O estilo do jogo
em cena chega à extensão pelo tópico `jogo.estilo` (`ler:jogo.estilo`).

A extensão que troca a chave de um estilo declara as de antes em `chaves_antigas` (até 8, na forma da chave, fora
do catálogo e sem a própria): com a extensão instalada, o perfil que
guarda uma chave antiga segue no estilo, e o `jogo.estilo` diz a chave de hoje. O arquivo do perfil não se
reescreve; o `perfil.jogo` leva a chave que o arquivo guarda, e a extensão que o lê reconhece também as antigas.

O campo `receitas_de_ambiente` traz as receitas de ambiente que só os jogos da extensão precisam, na forma de uma
linha de `docs/data/receitas-de-ambiente.csv` (`id`, `sinais`, `variavel` `WINEDLLOVERRIDES`, `valor`, `peca` no
próprio sinal ou ao lado do executável); valem só com a extensão ligada, com o id da extensão no id da receita.

## A extensão de tema

A extensão de tipo `tema`, com a permissão `tema`, troca as cores da interface e o lado dos botões da janela.
A escolha, o CSS de quem usa e os importados saem só do que é da pessoa (`<config>/mods/<id>/`), que a caixa lê e
não escreve: o processo da extensão que também tem um não muda a aparência da janela. O bloco `tema` do
manifesto aceita só estas chaves:

- `folha` (`":root{…}"`) ou `arquivo` (o caminho da folha dentro da pasta, `"tema.css"`), até 16 KB: as cores;
- `botoes`: `esquerda` ou `direita`, o lado em que a janela põe os botões de fechar, minimizar e maximizar.
  Sem extensão que o diga, vale o lado do sistema (no COSMIC, a direita);
- `cor_pela_opcao` e `botoes_pela_opcao`: o `id` de uma opção do tipo `ligado` da própria extensão; a cor (ou o
  lado) vale só enquanto essa opção estiver ligada (a escolha guardada, senão o `padrao`). Sem a chave, vale
  sempre. A instalação recusa, com a frase, a chave que aponta para opção que não existe ou que não é `ligado`,
  e a que liga uma escolha que o bloco não faz (`botoes_pela_opcao` sem `botoes`);
- `folhas_por_escolha` (`{escolha: arquivo}`) e `importados_por_escolha` (`{escolha: id de uma opção importar de
  formato tema}`): a cor vem da escolha de uma opção `escolha`, a que `cor_pela_opcao` aponta (a chave passa a ser
  obrigatória). Não andam com `folha` nem `arquivo`; a mesma escolha vem do pacote ou do importado, nunca dos dois; a
  escolha que o mapa não traz deixa a cor da casa. Cada arquivo do pacote passa pela conferência da folha ao instalar e ao
  ligar;
- `lados_por_escolha` (`{escolha: esquerda|direita}`): o lado vem da escolha da opção `escolha` que
  `botoes_pela_opcao` aponta, no lugar de `botoes`; os dois não andam juntos;
- `destaque_pela_opcao`: o `id` de uma opção `cor`, cujo valor pinta o destaque (`--green`), pela conferência do tema; `destaque_ligado_pela_opcao`, que só vale com ele, aponta uma opção `ligado` que acende e
  apaga o destaque;
- `logo_pela_opcao`: o `id` de uma opção `importar` de formato `logo`, cuja imagem a janela põe na logo, pela
  extensão ligada por último que a traz.

A cor e o lado se escolhem à parte: cada um vale pela extensão ligada por último que o traz, e as outras ficam
nos avisos (««X» também escolhe o lado dos botões, e vale o da «Y».»). Quem confere a folha é
`src/hefesto_dualsense4unix/mods/tema.py`:

- um bloco `:root{…}` só, sem seletor, sem `url()`, sem `@import`, sem barra invertida;
- só os tokens de cor da casa (`TOKENS_DA_CASA`) e os das categorias da aba Conexões (`--c-<tipo>`,
  `--sala-<tipo>`, `--mapa-<tipo>`); os plásticos (`--cosmic-red`, `--starlight-blue`…) ficam fora;
- cor por extenso (`#rrggbb`, `rgb()`, `rgba()`), nunca `var()`; os textos e os fundos, opacos;
- cada texto (`--fg`, `--texto-suave`, `--texto-mudo`, `--comment`, `--rot-campo`) passa de 4,5:1 e cada acento
  (`--green`, `--cyan`, `--purple`, `--orange`, `--pink`, `--red`, `--yellow`) de 3:1 contra cada fundo
  (`--app-bg`, `--panel`, `--elevated`). O token que o tema não diz fica com o valor da casa, e o `--rot-campo`
  que ele não diz segue o `--texto-suave` dele.

O tema reprovado não liga: o `mod ligar` e a chave da aba Experimental recusam com a frase do pior par
(«O tema de «X» não liga. O texto ficaria ilegível: «--rot-campo» sobre «--app-bg» dá 1,20:1, e o mínimo é
4,50:1.»). Com mais de um tema ligado, vale o ligado por último. A janela aberta vigia o registro e
troca o tema na hora, sem recarregar a página; a barra de cima e a variante do GTK seguem o fundo do tema.
`src/hefesto_dualsense4unix/interface/olhar.py --tema <arquivo>` fotografa as abas com ele, pela mesma conferência.

### O CSS de quem usa

A extensão de tema pode declarar UMA opção de `tipo` `css` (`padrao` falso de fábrica). Ligada, a janela põe o
`<config>/mods/<id>/meu.css` por cima da folha do tema, pelo mesmo vigia: salvar o arquivo repinta sem recarregar. É livre
(cor e layout), e quem confere é `src/hefesto_dualsense4unix/mods/meu_css.py`: nada de `url(`, `@import`, funções de
imagem, `expression(`, `\` nem `<`, até 16 KB, chaves em par e até 32 níveis, em arquivo comum (link e FIFO não se
abrem). Agrupam regras `@media`, `@supports`, `@container` e o
`@layer` com bloco; o `@layer` sem bloco não entra. O WebKit só deixa a folha de usuário vencer a da página com
`!important`, então a leitura o põe em cada declaração (menos dentro de `@keyframes`). O que a leitura recusa não se
aplica, e a janela da extensão diz a linha na forma curta, em vermelho («Linha 3: url()»); a frase longa fica no log.
O botão «Editar o meu CSS» cria o arquivo com um exemplo comentado e o abre no editor do sistema; o `mod atualizar`
não o toca, e o `mod remover` o deixa no disco (diz onde) para a extensão reinstalada o encontrar; desligar a opção ou
a extensão tira o CSS na hora. Com mais de uma extensão assim, vale a ligada por último.

A regra do topo cujo seletor começa por `headerbar` vale também na barra da janela, que é GTK e fica fora da página
(`regras_da_janela` em `meu_css.py`; `vestir_a_barra_de_quem_usa` em `interface/janela.py`, num provedor da tela na
prioridade de usuário). Os botões têm as classes `fechar`, `minimizar` e `maximizar`; o título e o subtítulo, as do
GTK (`.title`, `.subtitle`). `var(--token)` vira a cor do tema em uso. Na barra só entram cor, fundo, borda, cantos,
sombra, espaço e letra, até 48px (3em), sem medida negativa e sem letra `transparent`: o Hefesto recusa o resto com a
linha, como na página. A declaração que o GTK não entende fica de fora sozinha (a frase vai ao log), e desligar a
opção devolve a barra do sistema na hora.

## A extensão que substitui outra

O campo `substitui` do manifesto é a lista dos `id` das extensões de quem esta toma o lugar (sem repetir, na
forma de id, nunca uma das que vêm com o Hefesto, nunca o próprio usuário). Ao instalar ou atualizar esta, cada uma
das extensões que estiver instalada:

- para (é desligada, e o instalador espera a extensão parar; a que não para recusa a troca inteira, e as que já tinham
  sido desligadas voltam a seguir ligadas);
- passa as escolhas: a opção de `id` igual cujo valor a nova aceita vai para o `opcoes.json` da nova; a escolha
  já feita na nova vale mais; entre duas antigas, vale a primeira da lista. O modo do `livre` com `modos`
  (`<id>:modo`) passa do mesmo jeito, quando não é o `"soltar"` do padrão. O «sim» às permissões não passa: a
  permissão nova pede o do usuário;
- passa os arquivos de dados que a nova declara: o campo `leva_dados` é a lista de nomes (arquivo ou pasta, sem
  `/`, sem começar por ponto, até 16) da pasta de dados que o instalador copia da antiga para a da nova antes de a
  antiga sair; o que a nova já tem vale mais, entre duas antigas vale a primeira, o link não se segue nem se leva,
  a pasta nova nasce em `0700` e o arquivo em `0600` (`0700` o que a antiga executava). A cópia que falha desfaz o que
  pôs e recusa a troca inteira, com a antiga e os dados da antiga no lugar. O Hefesto de antes não conhece o campo e
  recusa o manifesto; a extensão que o declara pede o Hefesto que o lê no campo `hefesto`, e a recusa dele diz a versão;
- sai pelo caminho do remover (o código, os dados, o que é da pessoa menos o `meu.css` e a linha do registro).

A nova fica ligada quando alguma das antigas estava ligada e nada novo espera o «sim». A atualização sozinha que
substitui outra não troca o código: espera o «Atualizar», com a frase «A versão X toma o lugar de «Y».»; quando o
endereço de «Y» passa a trazer outro `id` (a troca de id), a espera fica na linha de «Y», onde o «Atualizar» está. O
`Resultado` da instalação traz os `id` que saíram (`substituidas`), e a linha de comando e a aba Experimental
dizem «Saiu a «Y».» pelo nome que a substituída tinha no registro (sem ele, ou quando é o mesmo nome da que entrou,
pelo `id`; o mesmo vale para o «toma o lugar de»).

A extensão cujo `id` está no `substitui` de uma instalada não se instala nem se atualiza por cima: a instalação recusa,
antes de gravar qualquer coisa, com a frase ««X» está substituída por «Y», que já está instalada.», e a instalada fica
inteira. Vale para toda extensão; removida a substituta, a antiga volta a instalar. Quando os dois nomes são o mesmo, a
frase nomeia cada uma pelo `id`. A exceção é a volta de versão: a antiga instalada do MESMO endereço da substituta (a
mesma pasta, letra por letra, ou o mesmo git) toma o lugar da substituta; esta sai pelo caminho do `substitui` (para,
passa as escolhas e o `meu.css`, é removida), e os arquivos que a substituta declara em `leva_dados` voltam à pasta de
dados da antiga, o mesmo caminho da ida ao contrário.

## O som do computador (`sistema.som`)

O serviço tem um medidor do som do computador
(`src/hefesto_dualsense4unix/daemon/subsystems/som_do_sistema.py`), e só ele publica o `sistema.som`:

- **Só com assinante.** A cada 0,5 s ele pergunta se alguém assina o tópico. Sem assinante não há captura,
  thread, arquivo nem evento. Com o primeiro, abre a captura de pico (o medidor da casa, o mesmo do nível do
  microfone) no monitor da saída padrão do computador; quando o último sai, fecha a captura e publica um último
  `{t, nivel: 0}`.
- **A saída padrão vem do retrato do som**, o leitor único do servidor, a cada 2 s; o serviço não abre `pactl`
  próprio para isso. A saída que muda no meio (alto-falantes para fone, fone para o controle) reabre a captura na
  fonte nova; a que falta (servidor em recuo, resposta vazia, nome `@...`) publica zero e não abre nada.
- **O ritmo e a forma.** A cada 125 ms, `{t, nivel}`: `t` é o relógio monotônico do serviço e `nivel` o maior
  pico desde a última publicação, sempre finito e de 0 a 1. Nunca vai áudio, nem por faixa de frequência.
- **O servidor de som não é tocado.** É um fluxo de leitura e mais nada: nenhum módulo carregado, nenhum fio,
  nenhuma troca de saída padrão. Quando a saída padrão é o próprio controle (cabo ou rádio), medir o monitor
  dele só lê e não fecha laço de realimentação.
- O nível é um só por computador: vale igual para todo modo (DualSense, Xbox, mouse e teclado), cabo e rádio, de
  um a quatro controles.

## As permissões

A permissão é uma palavra do manifesto, mostrada antes do «sim»; a que o Hefesto não conhece recusa o manifesto.
Cada uma abre só o que a frase de produto diz:

- **Ler**, uma por tópico de `eventos.assinar`: `ler:estado`, `ler:botoes`, `ler:entradas`, `ler:movimento`,
  `ler:luz`, `ler:bateria`, `ler:conexao`, `ler:jogo.vibracao`, `ler:jogo.gatilho`, `ler:jogo.haptica`, `ler:jogo.som`,
  `ler:microfone.nivel`, `ler:jogo.identidade`, `ler:jogo.memoria`, `ler:jogo.tela`, `ler:jogo.estilo`,
  `ler:jogo.acessorio`, `ler:perfil.jogo`, `ler:modo.aba`, `ler:acessorios.gesto` e `ler:sistema.som`;
- **Escrever**, uma por canal: `escrever:luz`, `escrever:vibracao`, `escrever:gatilho`, `escrever:haptica`,
  `escrever:som`, `escrever:leds`, `escrever:luz_do_mic`, `escrever:corpo`, `escrever:alto_falante` e
  `escrever:mira`;
- **Rede**, uma só por extensão: `rede:nenhuma`, `rede:maquina`, `rede:local` ou `rede:internet`;
- **Publicar e pedir:** `publicar:jogo.acessorio`, `publicar:acessorios.estado`, `pedir:luz.pulso`,
  `pedir:lancador.abrir` e `pedir:acessivel`;
- **As avulsas:** `bluetooth`, `lancador`, `tema`, `aparelhos`, `jogos` e `gesto`.

## O teto das assinaturas, dos pedidos e das conexões

Três tetos guardam o laço que serve os quatro controles, iguais para qualquer controle, no cabo e no rádio:

- **Assinatura.** O `eventos.assinar` é idempotente por conexão e tópico: a segunda chamada do mesmo tópico não abre
  fila, tarefa nem assinante, e a resposta é a de sempre. Só atualiza o que a chamada traz de novo: os `dedos` (que
  seguem ligados até o `eventos.desassinar`), a memória pedida de `jogo.memoria` (o leitor troca na mesma fila) e as
  regiões de `jogo.tela`. O estado que a primeira chamada já mandou não se repete.
- **Pedido.** Cada conexão aceita até 200 pedidos por segundo (`TETO_DE_PEDIDOS_POR_SEGUNDO`), de qualquer método,
  na janela de 1 s; o seguinte recebe `-32014`, «pedidos demais», entra na conta de recusas da extensão e não conta na
  janela. A porta escreve uma linha no diário do serviço (`mods_porta_pedidos_demais`) por minuto e por conexão.
- **Conexão.** A ficha tem até 4 conexões vivas (`CONEXOES_POR_FICHA`); o `mod.ola` da quinta recebe `-32014` e entra
  na mesma conta. A conexão que sai devolve a vaga. O `aparelho.abrir` não conta: a conexão dele vive só o pedido.

### A conexão que fecha e o que a extensão pediu

O pedido é da extensão, não da conexão que o fez, e vale enquanto a extensão tiver uma conexão na porta. Quando
uma conexão fecha e outra da mesma extensão segue viva, fica tudo o que a extensão pediu: os padrões de
`haptica.registrar` e `som.registrar`, os toques em curso, os pedidos de luz, gatilho, leds e vibração, o <!-- ref-externa: método da porta das extensões, não do daemon -->
`corpo.ligar`, o `alto_falante.ligar`, o `mira.peso`, o `mira.ligada: false`, a `vibracao.escala` e o último
`acessorios.estado`, dado por qualquer uma das conexões. Sai sempre o que é da própria conexão: as tarefas, as
assinaturas, as funções do acessório publicadas pela conexão e os motores que a conexão deixou ligados, se nenhum
pedido vivo os segura. Quando fecha a última conexão, sai tudo, e os gestos do PS voltam aos de sempre. Vale igual
para os quatro controles, no cabo e no rádio.

## Os erros

Além dos códigos do IPC principal (`-32700`, `-32600`, `-32601`, e `-32003` para parâmetro inválido), a porta tem seis próprios:

| código | quando |
| --- | --- |
| `-32010` | falta a permissão (a mensagem nomeia: «falta a permissão ler:botoes») |
| `-32011` | o pedido é mais fraco que o pedido vivo no canal, do jogo ou de outra extensão (`data.vence`), ou o controle está no Modo Nativo (no canal que o jogo usa) ou no Steam Input (`data.modo`), ou o jogo manda a háptica própria àquele controle (`haptica.tocar` e `vibracao.set`, `data.motivo: "haptica_do_jogo"`); no `luz_do_mic.set`, apagar a luz com o microfone aberto (`data: {vence: "microfone", canal: "luz_do_mic"}`); no `acessivel.ligar`, o Modo Nativo ou o Steam Input (`data: {canal: "acessivel", modo}`) e a outra extensão com o modo valendo (`data: {canal: "acessivel", vence: "extensao:<id>"}`) | <!-- ref-externa: método da porta das extensões, não do daemon -->
| `-32012` | quem é você: ficha desconhecida, processo estranho ou primeira palavra errada |
| `-32013` | o serviço não conseguiu aplicar a escrita, ou a seção não ouve a extensão (`data.motivo: "secao"`); no `acessivel.ligar`, o mouse e o teclado virtuais não abriram | <!-- ref-externa: método da porta das extensões, não do daemon -->
| `-32014` | o teto de efeitos daquele controle está cheio, a conexão passou de 200 pedidos por segundo («pedidos demais»), a extensão já tem 4 conexões abertas ou o `aparelho.abrir` passou de 4 por segundo |
| `-32015` | pelo rádio, sem vaga para o som daquele controle |

Toda escrita sem `uniq` é recusada com `-32003`, porque escrever em todos é proibido. Em toda escrita
vale o pedido mais forte do canal (ver «O teto e o mais forte»).

## Nota de verificação (20/10/2026)

`perfil.jogo` é uma permissão de leitura da porta (`ler:perfil.jogo`), não um método do IPC: o espaço de nomes `perfil.` ganhou métodos de IPC (`perfil.ativacao.set` e os dois irmãos), e o nome da permissão continua certo.

`mira.peso` é um método da porta, não do IPC: o espaço de nomes `mira.` é também o do `mira.set` do IPC, e os dois não se cruzam.
