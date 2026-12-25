# Para quem desenha

Este guia é para a pessoa de UI e UX que vai avaliar e redesenhar a interface do Hefesto sem nunca ter visto o
projeto. Ele diz o que é o produto, que telas existem, que regras valem e por quê, como abrir o pacote de desenho no
Figma e como devolver o trabalho para que ele volte ao código sem tradução à mão. No pacote, ele é o
`LEIA-PRIMEIRO.md`; no código do Hefesto, `docs/design/PARA-QUEM-DESENHA.md`. Os caminhos entre crases
(`src/…`, `assets/…`, `scripts/…`) são do código, para quem o mantém.

Onde a informação ainda falta, o texto diz **a confirmar**.

## 1. O que é o Hefesto

O Hefesto faz o DualSense (o controle do PS5) funcionar por inteiro no Linux: gatilhos adaptativos, barra de luz,
vibração, giroscópio, touchpad, microfone e alto-falante. Ele reconhece também o DualSense Edge, o Nintendo Pro, o
8BitDo e outros controles, e faz o jogo enxergar o controle como um DualSense, um Xbox, um Nintendo Pro, ou como mouse
e teclado.

Para quem é:

- **Para qualquer pessoa, em qualquer PC com Linux.** O produto é de acessibilidade: há ajustes para pouca força,
  pouco alcance, uma mão só e tremor. Não há tela pensada para uma máquina, um jogo ou um lançador específico.
- **Até quatro jogadores ao mesmo tempo**, cada um com o seu controle, por cabo (USB) ou por rádio (Bluetooth), em
  qualquer mistura e em qualquer ordem de ligar. O controle que sai e volta, noutra porta, mantém a luz e o número do
  jogador, como num videogame.
- **Quem joga pode estar longe do teclado.** A janela também se navega pelo próprio controle, do sofá, numa TV.

### Onde a interface roda

- É uma janela GTK com uma página HTML dentro (WebKitGTK). Cada tela é um HTML gerado pelo código Python:
  `interface/abaNN.py` (em `src/hefesto_dualsense4unix/`) gera a página da aba NN. O CSS e o JavaScript comuns ficam em
  `src/hefesto_dualsense4unix/interface/topo.html`, `src/hefesto_dualsense4unix/interface/base-comum.css` e
  `src/hefesto_dualsense4unix/interface/base-comum.js`.
- **O tema Escuro é o padrão.** O tema Claro é uma opção do Gerenciador de tema, uma extensão que já vem instalada e
  se configura na aba Experimental. A página não troca sozinha quando o sistema muda de claro para escuro. A barra de
  título da janela (a do GTK) acompanha o tema da página.
- A pessoa pode trazer um tema próprio, um `.css` só com as cores do `:root`. Antes de valer, esse tema passa por uma
  régua de contraste (seção 3).
- A pessoa pode trocar a logo por uma imagem dela (PNG, JPEG ou WebP).

## 2. As telas

Toda tela das nove abas tem a mesma moldura:

- **O cabeçalho:** a logo num disco, o nome «Hefesto» com «DualSense4Unix» embaixo, a fita **Selecionar:** (Todos e
  um chip por controle, que escolhe a quem o ajuste vale), o **Perfil ativo**, o selo de conectado e o cadeado
  **Travar navegação**.
- **A barra das abas:** Jogar · Gatilhos · Iluminação · Vibração · Navegação · Conexões · Sistema · Perfis ·
  Experimental.
- **O rodapé:** Aplicar, Salvar perfil, Importar e Exportar.

São 14 telas: as nove abas e cinco páginas que abrem dentro da janela.

| arquivo no pacote | tela | o que a pessoa faz nela |
| --- | --- | --- |
| `01-jogar.html` | Jogar | Liga e desliga o Hefesto, escolhe o modo (como o controle chega ao jogo) e vê cada controle num cartão: bateria, conexão, sensores ao vivo, botões apertados, microfone e alto-falante. |
| `03-gatilhos.html` | Gatilhos | Uma coluna por controle: escolhe o efeito do L2 e do R2, a intensidade, e cria efeitos novos. |
| `04-iluminacao.html` | Iluminação | Uma coluna por controle: a cor da barra de luz, o brilho, o número do jogador, as cinco luzinhas e os efeitos de luz. |
| `05-vibracao.html` | Vibração | Uma coluna por controle: a força dos motores e da háptica, os efeitos e o teste de vibração. |
| `06-navegacao.html` | Navegação | O controle como mouse e teclado, o que cada botão faz no computador, os gestos do PS, a troca de botões e a acessibilidade (uma mão só, tremor, zona morta). |
| `07-lancadores.html` | Experimental | As extensões instaladas (ligar, configurar, remover) e os lançadores de jogos (Steam, Heroic, Flatpak). |
| `08-conexoes.html` | Conexões | Um cartão por controle, os conselhos do exame (com o botão que resolve) e o rádio: adaptadores Bluetooth, parear e equilibrar. |
| `09-sistema.html` | Sistema | O estado do serviço, as atualizações, o tamanho da interface, o perfil de bateria e o registro para relatar problema. |
| `10-perfis.html` | Perfis | A lista de perfis por jogo e o editor: nome do jogo, estilo de jogo e o que cada controle guarda. |
| `calibrar-sensores.html` | Calibrar giroscópio | Mede o zero do giroscópio de cada controle parado, em três passos. |
| `mapa-do-controle.html` | Mapa do controle | O desenho do controle com o que cada botão faz, por modelo e cor do plástico. |
| `mapa-das-portas.html` | Mapa das conexões | A cadeia de entradas USB e hubs do computador, frente e trás. |
| `mapa-do-radio.html` | Rádio e adaptadores | Os adaptadores Bluetooth, quem está no ar em cada um, procurar e conectar. |
| `primeiros-passos.html` | Primeiros passos | O que a instalação deixou pronto, o que espera o reinício e a medida das entradas USB. |

O que cada botão faz, aba por aba, está em [abas.md](https://github.com/Hefesto-Team/hefesto-dualsense4unix/blob/dev/docs/usage/abas.md).

### Os estados

As mesmas telas mudam bastante com o que está ligado. O desenho tem de funcionar em todos estes estados:

| estado | como aparece hoje |
| --- | --- |
| sem controle nenhum | Na Jogar, o lugar do cartão aparece tracejado, com o disco do número no meio e nenhuma palavra. As colunas das outras abas ficam vazias. |
| um controle | Um cartão e uma coluna. A fita mostra um chip só. |
| quatro controles | Quatro cartões, quatro colunas lado a lado, quatro chips na fita. É o caso mais apertado na largura: o nome comprido corta com reticências, e o texto inteiro aparece na dica. |
| cabo e rádio misturados | Cada controle diz a sua conexão (USB ou BT), e os do rádio aparecem também no adaptador em que estão. |
| controle saindo e voltando | O lugar fica vazio e volta com o mesmo número e a mesma cor. |
| carregando | Um giratório no lugar do conteúdo, nunca a frase «não responde». |
| serviço parado | O selo de conectado some, e o Perfil ativo ocupa o lugar dele. |
| ajuste aceito ou recusado | O campo ganha uma borda verde (aceito) ou laranja (recusado) por um instante. |
| jogo no comando | Com o **Modo automático** ligado, o que o jogo decide fica esmaecido e sem clique. |

No pacote, cada tela sai com os dados de exemplo do gerador: dois controles ligados, um pelo cabo e outro pelo
rádio, e o lugar vazio dos outros dois, sem o serviço vivo por trás, e com os Primeiros passos já feitos, acesa como
na tela em uso. A Jogar com os Primeiros passos por acabar (a faixa no topo e os quadros travados) sai à parte, em
`01-jogar-primeiros-passos.png` e no SVG de mesmo nome. Os estados sem controle, um controle e carregando não saem
como telas à parte: desenhe-os a partir das descrições acima.

## 3. As regras de desenho

Há três grupos de regras. As de acessibilidade não se negociam. As do produto têm um porquê fixo, mas a forma pode
mudar. As escolhas visuais da casa podem e devem ser questionadas.

### Regras de acessibilidade (fixas)

1. **Contraste.** Texto e rótulo de campo passam de 4,5:1, e cada cor de destaque passa de 3:1, sobre os três fundos:
   `--app-bg`, `--panel` e `--elevated`. A régua do Gerenciador de tema recusa o tema Claro ou o importado que não
   passe. Por quê: pouca visão e tela de TV vista de longe.
2. **A cor nunca vem sozinha.** Todo estado tem símbolo e cor juntos (✓, ◆, o ponto aceso), porque há quem não
   distinga verde de laranja.
3. **A página não rola na vertical.** Tudo cabe na vista de 1212 × 809 px. Quem navega pelo controle, ou tem pouca
   força e pouco alcance, paga caro por cada rolagem. Rolar por dentro de um quadro só vale onde já se decidiu assim:
   a lista de extensões, e a lista de perfis quando a janela é baixa.
4. **Três tamanhos de interface.** Padrão (100%), Confortável (125%) e Espaçoso (150%), na aba Sistema. O desenho tem
   de caber nos três. Onde a janela não comporta o tamanho escolhido, ele cede ao maior que cabe.
5. **O foco se vê.** O elemento com o foco tem um contorno de 2 px em ciano, porque a janela se navega pelo controle e
   pelo teclado.
6. **Texto curto e sem termo técnico.** A tela fala com quem joga, não com quem programa. Palavras como «uinput»,
   «hidraw», «env», «MAC» e «linha de comando» não aparecem na tela. A lista completa fica em
   `src/hefesto_dualsense4unix/interface/frases_banidas.py`. O texto cortado por reticências ganha a dica com o texto
   inteiro.
7. **Nada pisca mais que três vezes por segundo.** A luz do controle já segue esse teto, por causa da epilepsia
   fotossensível, e a tela deve seguir o mesmo (**a confirmar** como regra escrita para a tela). O movimento é curto
   (de 120 a 240 ms) e se desliga, em toda tela, onde o sistema pede menos movimento (`prefers-reduced-motion`).

### Regras do produto (o porquê é fixo, a forma pode mudar)

1. **O aparelho faz o que a tela mostra.** A tela é a verdade sobre o estado do controle: nunca mostra o que não está
   valendo. Todo botão desenhado precisa de uma função que exista. Botão novo pede a função junto.
2. **O controle desenhado tem a borda na cor do plástico.** A pessoa reconhece o próprio controle entre quatro pela
   cor, como num videogame. A cor vem do aparelho, de uma lista pública com cerca de 30 edições (Cosmic Red,
   Starlight Blue, Midnight Black e outras): o desenho tem de funcionar com qualquer uma delas.
3. **Nenhuma peça do controle aparece acesa sem ser apertada**, e nenhuma aparece fora do eixo. O desenho em repouso
   mostra o controle em repouso.
4. **Um giratório no lugar da espera.** Quem espera vê que algo está andando, nunca um recado de culpa.
5. **Nada de recado na tela.** O que aconteceu vai para o registro. Não se narra o gesto nem se explica com
   parágrafos: mostra-se. A descrição de um efeito mora na dica (o texto que aparece ao passar o mouse), nunca fixa
   na tela.
6. **Uma fonte só.** O que aparece em várias telas (modos, rótulos, as cores dos jogadores) tem um desenho só.
   Telas irmãs, como as colunas da Gatilhos, Iluminação e Vibração, se desenham juntas.
7. **As cores dos jogadores (1 a 8)** são as cores que a barra de luz do controle acende. Elas moram em
   `src/hefesto_dualsense4unix/core/led_control.py` e não estão no pacote. Mudar essas cores pede conversa, porque
   mudam também o aparelho.

### Escolhas da casa (questione à vontade)

Estas escolhas foram feitas sem pessoa de design no projeto. São justamente o que se quer avaliar.

- **A paleta.** O Escuro deriva da paleta Dracula: fundo `#21222c`, painel `#282a36`, texto `#f8f8f2`, destaques em
  verde, ciano, roxo, rosa, laranja e amarelo. O Claro foi derivado dela à mão. O verde marca o que
  está ligado, o que foi aceito e o botão que confirma (Aplicar, Ativar); o rótulo dos campos não é verde.
- **A logo.** Um anel com gradiente de ciano a roxo e rosa, uma chama, uma bigorna e um martelo. Ela aparece num disco
  no cabeçalho, no ícone do aplicativo e na bandeja.
- **O nome em duas cores:** «Hefesto» em rosa e o «4» de «DualSense4Unix» em verde.
- **As fontes.** Space Grotesk no texto e JetBrains Mono nos números e leituras ao vivo. Os poucos
  símbolos que as duas não têm (✓, ◆, ▸ e outros) vêm de um recorte da DejaVu Sans.
- **O vermelho.** A regra de hoje é não usar vermelho em tela nova: ele lê como alarme, e o laranja marca o que foi
  recusado. Nenhum botão é vermelho. Ainda há vermelho em alguns lugares antigos: o selo de falha na Sistema, o ponto
  do que está fora do ar, a barra do giroscópio e o traço da força enquanto grava, na Experimental. Uma proposta
  coerente para erro e perigo é bem-vinda.
- **A inicial maiúscula** em todo texto, até nos botões, e o resto em minúsculas.
- **As medidas.** Altura de 36 px para as escolhas e de 34 px para os botões de ação, espaço de 14 px entre os
  blocos e 14 px dentro de cada quadro.
- **O movimento.** O giratório é um analógico girando. A entrada das seções é um deslize curto, com curva suave.
- **A arrumação das abas:** a ordem, os nomes e o que fica em cada uma.

## 4. Os limites técnicos

- **O motor é o WebKitGTK**, e a versão muda com a distribuição Linux. Hoje o código já usa flex, grid, `:has()`,
  `dvh`, variáveis CSS, `@font-face` local, transições e `@keyframes`. Evite desfoque de fundo (`backdrop-filter`),
  sombras enormes, filtros SVG, vídeo e WebGL: pesam em PC fraco, e o produto não pode pesar o PC de quem joga.
  **A confirmar:** a versão mínima do WebKitGTK que se garante.
- **Nada vem da rede.** Fontes, imagens e ícones moram no produto. Nenhuma página pede recurso fora da máquina.
- **As fontes têm de ser livres** (SIL Open Font License ou equivalente), de preferência variáveis e em `.ttf`, com o
  arquivo da licença junto. Hoje são as três de `src/hefesto_dualsense4unix/interface/assets/fontes`; a origem e
  a licença de cada uma estão em [ORIGEM.md](https://github.com/Hefesto-Team/hefesto-dualsense4unix/blob/dev/src/hefesto_dualsense4unix/interface/assets/fontes/ORIGEM.md).
- **SVG limpo.** Os ícones do sistema saem da logo pelo librsvg, que ignora `transform-box` e `transform-origin`.
  Então: sem esses dois atributos, sem filtros (`<filter>`), sem imagem embutida, com o texto convertido em contorno e
  com cores chapadas ou gradientes lineares e radiais. A logo de hoje ainda usa filtros de contorno e de sombra
  interna, que o Figma não importa fielmente.
- **O tamanho da janela.** A área desenhada é de 1212 × 809 px, mais a barra de título do GTK, de 39 px. A janela
  encolhe até a metade (606 × 443 px), com zoom, e cresce sem teto. O desenho de referência é o de 1212 × 809 a 100%.
- **A barra de título é do GTK.** Ela aceita cor, fundo, borda, cantos, sombra, espaço e letra, até 48 px de altura.
  Os botões de fechar, maximizar e minimizar ficam do lado que o sistema usa.
- **A logo trazida pela pessoa** é PNG, JPEG ou WebP, com até 256 KB e de 16 a 1024 px de lado. A logo da casa é SVG.
- **Nem toda cor é variável hoje.** Algumas cores ainda estão fixas no CSS, como o ciano do botão pressionado
  (`#0e7c8c` e `#5fd3e6`) e o fundo da dica e do menu. Elas não mudam pela volta das variáveis. Uma proposta que as
  transforme em variáveis é bem-vinda.

## 5. O pacote

O pacote é um `.zip` gerado do código por `scripts/pacote_de_design.py exportar <pasta>`. Ele não fica no
repositório: gera-se de novo a cada rodada, sempre do código de hoje.

| pasta ou arquivo | o que tem |
| --- | --- |
| `LEIA-PRIMEIRO.md` | este guia |
| `manifesto.json` | uma linha por arquivo: o caminho no pacote, o tipo, de onde ele saiu no código e como abri-lo no Figma |
| `variaveis/` | as variáveis de cor, tipo, espaço, raio, sombra e movimento em JSON no formato DTCG (W3C Design Tokens): `escuro.tokens.json` e `claro.tokens.json`, um por modo, para a importação nativa do Figma, e `hefesto.tokens.json`, os dois modos num arquivo só, para o plugin Tokens Studio |
| `telas/` | cada tela em Escuro e em Claro: PNG em 1x e 2x, o SVG (`telas/svg/`) e o HTML autossuficiente de cada uma; o `indice.json` diz o nome, a aba, o que a tela faz e o tamanho da janela de cada uma |
| `marca/logo/` | a logo em SVG, em PNG de 16 a 512 px (`png/`) e a imagem de divulgação do projeto (`referencia/`) |
| `marca/icones/` | os ícones do aplicativo e da bandeja |
| `marca/glifos/` | os glifos: o símbolo de cada peça do controle (botões, direcional, gatilhos, sensores) |
| `marca/controles/` | os desenhos dos controles (DualSense, Edge, Xbox, Nintendo Pro, 8BitDo, genérico, teclado e mouse) e o mapa de peças do DualSense; o `LEIA.md` da pasta diz o papel de cada um, porque dois nomes parecidos são dois papéis |
| `marca/fontes/` | as fontes e as licenças |
| `volta/` | o `LEIA.md` que diz como devolver, e o lugar do que volta sem se aplicar sozinho: as suas notas, referências e comentários, e as telas redesenhadas em `volta/telas/` |

O nome exato de cada arquivo está no `manifesto.json`. O `.zip` se chama `hefesto-design-<versão>.zip`, com a versão
do produto de que saiu.

## 6. Abrir no Figma, passo a passo

1. **Descompacte o `.zip`** numa pasta. Este guia é o `LEIA-PRIMEIRO.md` dele, e o `volta/LEIA.md` resume a devolução.
2. **Instale as fontes** de `marca/fontes/` no computador (ou confira que o Figma já as tem: as duas estão no Google
   Fonts; a `DejaVuSans-simbolos.ttf` só vem no pacote). No navegador, o Figma precisa do instalador de fontes dele
   para usar fonte local.
3. **Importe as variáveis** de `variaveis/`. No painel de variáveis locais (Variables), crie uma coleção e arraste
   `escuro.tokens.json` e `claro.tokens.json` juntos: cada arquivo vira um modo da mesma coleção
   ([ajuda do Figma](https://help.figma.com/hc/en-us/articles/15343816063383-Modes-for-variables)). Numa coleção que
   já existe, use o botão direito no modo e **Import mode**. Mais de um modo por coleção pede um plano pago do Figma.
   Sombras e curvas de movimento entram como texto, porque as variáveis do Figma não têm esses tipos; quem usa o
   plugin [Tokens Studio](https://docs.tokens.studio/manage-settings/token-format), com o formato W3C DTCG ligado,
   importa o `hefesto.tokens.json`, que traz esses tipos inteiros.
4. **Abra os SVG** de `marca/` arrastando cada um para o canvas: eles entram como vetor. No mapa de peças do DualSense,
   cada camada tem o nome de uma peça (`cross`, `dpad_up`, `l2`, `touchpad`…). Esse nome é o que o código usa para
   acender a peça, então não renomeie nenhuma camada.
5. **Traga as telas.** Há três caminhos:
   - **Para avaliar:** coloque o PNG 2x de cada tela num frame de 1212 × 809 (o 2x no tamanho 1x) e trave a camada.
   - **Para redesenhar em camadas:** arraste o SVG da tela, de `telas/svg/escuro/` ou `telas/svg/claro/`, para o
     canvas (ou abra no Boxy SVG): ele entra em vetor, no tamanho da janela, sem filtro nem composição que o
     importador perde. Quando a tela rola, o `-inteira` traz a tela toda.
   - **Pelo plugin html.to.design,** aba File, solte o HTML autossuficiente da tela, com a largura da janela que o
     `telas/indice.json` indica. O HTML já traz as fontes e as imagens dentro dele. A conversão nunca é perfeita:
     confira sempre contra o PNG. Não converta o HTML em PDF para importar: o PDF passa pelo cairo, que pinta as
     sobreposições com filtros que o Figma perde, e a tela entra preta.
6. **Ligue as camadas às variáveis.** Assim, trocar uma cor na variável muda todas as telas, nos dois modos.

## 7. Devolver o trabalho

Devolva **o mesmo pacote, com o mesmo layout de pastas e com o `manifesto.json`**, num `.zip`. Mexa só no que você
mudou e não renomeie nem mova arquivo, pasta, variável ou camada: a volta casa cada coisa pelo nome. Arquivo novo
entra na pasta do seu tipo, e a variável nova pode entrar. A variável que sumir do arquivo fica como está no código.
Arquivo fora das pastas do pacote é recusado; os de sistema (`__MACOSX`, `.DS_Store`, `Thumbs.db`) são ignorados.

### O que a volta aplica sozinha

| peça | como devolver | para onde vai no código |
| --- | --- | --- |
| variáveis | No painel Variables, botão direito no modo e **Export mode** (ou **Export modes**), e ponha o arquivo de cada modo por cima do de `variaveis/`: o nome pode ser o que o Figma dá, desde que diga o modo (`Escuro`, `Claro`). Quem usa o Tokens Studio devolve o `hefesto.tokens.json`. Os mesmos nomes de variável. | o Escuro, no `:root` de `src/hefesto_dualsense4unix/interface/topo.html` e em todo lugar que repete a mesma variável; o Claro, na folha da extensão Gerenciador de tema ([hefesto-mod-tema](https://github.com/Hefesto-Team/hefesto-mod-tema)), quando quem mantém o código a tem ao lado. Antes de escrever, os dois modos passam pela régua de contraste da seção 3: se um deles reprovar, nada se escreve |
| logo | SVG quadrado, com o mesmo nome, por cima do arquivo de `marca/logo/`. Siga as regras de SVG limpo da seção 4 e confira a leitura a 16 px (bandeja), 66 px (cabeçalho) e 256 px (ícone). | `src/hefesto_dualsense4unix/interface/assets/hefesto-logo.svg`, de onde os ícones são gerados |
| glifos | SVG com o mesmo nome e o mesmo `viewBox` (32 × 32), numa cor só, por cima do arquivo de `marca/glifos/` | `assets/glyphs` |
| controles | SVG com o mesmo nome, a mesma prancheta e os mesmos nomes de camada. No Figma, exporte com a opção de incluir o atributo `id` ligada e sem achatar os grupos. Se a prancheta ou o nome de uma camada mudar, o desenho volta como proposta, não sozinho. | `assets/control-svg` e o mapa de peças do DualSense |
| ícone da bandeja | SVG com o mesmo nome, por cima do de `marca/icones/` | `assets/simbolico` |
| fontes | o arquivo da fonte com o mesmo nome, por cima do de `marca/fontes/` | `src/hefesto_dualsense4unix/interface/assets/fontes`, com a soma nova no `ORIGEM.md` |

A volta compara o desenho, não os bytes: um SVG que o Figma regravou sem mudar o desenho não muda nada no código.

### O que volta como proposta

As telas não voltam sozinhas: cada tela é gerada pelo código, e a proposta vira código depois de escolhida. Também
voltam como proposta, numa linha de aviso para quem mantém o código: a variável nova, o glifo, o desenho e a fonte
novos, o glifo que saiu da caixa de 32 × 32 e o controle que perdeu o nome de uma camada.

- Ponha a proposta de cada tela em `volta/telas/` (crie a pasta), em PNG 2x ou PDF, um arquivo por tela e por tema.
  O nome começa pelo nome da tela no pacote, por exemplo `01-jogar-escuro.png` e `01-jogar-claro.png`.
- Desenhe também os estados da seção 2 que a proposta muda, um arquivo por estado:
  `01-jogar-escuro-sem-controle.png`.
- Ponha em `volta/`, ao lado da pasta das telas, as notas: o endereço do arquivo no Figma e o que muda em cada tela,
  em poucas linhas.

## 8. O que acontece depois da volta

1. Quem mantém o código roda `scripts/pacote_de_design.py importar <pacote>`. Sem `--aplicar`, o comando só mostra o
   que mudaria, linha por linha; as linhas que começam por «a mão» ou trazem «revisar» são as propostas, que não se
   aplicam sozinhas. Um pacote devolvido sem nenhuma edição não muda nada.
2. Com `--aplicar`, as variáveis, a logo, os glifos e os controles entram num ramo separado. Ali, passam pelas mesmas
   réguas de sempre: o contraste da seção 3, o SVG limpo e os ícones gerados da logo.
3. As propostas de tela são comparadas lado a lado com a tela de hoje e escolhidas antes de virar código. A tela muda
   só depois dessa escolha. Quem implementa compara a tela pronta com a proposta, nos dois temas e nos três tamanhos.

## 9. O que ainda está a confirmar

- A versão mínima do WebKitGTK que se garante (seção 4).
- Como os glifos se recolorem no tema Claro: hoje o traço deles é fixo em `#f8f8f2`, a cor do texto do Escuro.
