# A língua desta casa — o glossário que a tela e o código falam

**06/09/2026.** Pedido: cuidar da documentação completa do projeto, para que todos falem sempre
a mesma língua.
No mesmo dia veio o motivo: o termo antigo da ferramenta
tinha se espalhado pelo layout nas levas anteriores; ele sai, trocado por
termos simples para o usuário comum, e «feature» fica. A palavra que nomeava
a ferramenta saiu em 15/09/2026, por ordem de produto.

**O que está em negrito ou itálico na coluna «na tela» das seções 1 a 3 é o que as páginas
publicadas escrevem, letra por letra**; o que é descrição, nome de casa ou nome que o manifesto
de uma extensão traz fica sem destaque. A régua é
`tests/unit/test_os_textos_de_quem_contribui_batem_com_o_produto.py`.

**Uma palavra, um significado, e dois registros:** o que a TELA diz (para quem usa
e para qualquer usuária) e o que a CASA diz (código, sprints, commits). Quando
os dois divergem, a coluna da tela manda no texto de tela, e a da casa manda no
nome de arquivo e de função. **Texto de tela não inventa termo: ele vem do
dono** (`app/actions/*`, `app/textos_de_aplicacao.py`), e o que não está aqui
se acrescenta aqui antes de entrar na tela.

## 1. O aparelho e a ligação

| na tela | na casa | o que é |
| --- | --- | --- |
| **controle** · **P1** a **P4** (jogador) | `controle`, `assento` (`p1`..`p4`), `uniq` (o endereço, nunca na tela) | um DualSense na mão de alguém; o número é o assento, não o aparelho |
| **USB** · **BT** | `usb` · `bt` (chave crua); a palavra vem de `home_actions.palavra_do_transporte` | por onde o controle fala com a máquina. **A palavra é de produto, 21/09/2026**, com a janela aberta na frente do usuário: primeiro a caixa («cabo» e «bt» estavam em minúsculas), depois a palavra («USB» e «BT» ficam, por serem melhores que «cabo» e «bt»). Isso REVOGA a I9 de 25/08, que trocara `USB`/`BT` por `cabo`/`rádio` — o que a I9 mediu (quatro dialetos na mesma janela) continua valendo, e o dono segue sendo um só. **O ganho: a tela e o DESENHO passaram a dizer a mesma palavra** — `interface/monta.MESA` sempre disse `USB`/`BT`. **`cabo`/`rádio` continua sendo a língua do MAPA DE CANAIS** (`docs/data/mapa-controles.csv`), que é dado e não tela. A contagem do topo (`2 USB · 0 BT`) deixou de ser exceção: a contagem é a regra agora |
| **os controles** · **todos** · P1 e P2 | `mesa` (só como nome interno: `mesa_viva.py`, `app/mesa.py`) | **"mesa" não entra em texto de tela.** Decisão de produto, 05/09 e 06/09: a palavra sai, a feature fica |
| **serviço** | `daemon`, `hefesto-dualsense4unix.service` | o que roda por trás, fala com o aparelho e responde à janela |
| **barra de luz** · **luzes de jogador** · luz do microfone | `lightbar`, `player_leds`, `mute_led` | as três luzes do DualSense |
| **gatilho** (L2/R2) · **efeito** | `trigger`, `TriggerEffect` | o gatilho adaptativo e o que ele faz na mão |
| **vibração** · motor forte / fraco · **degrau** (Economia · Balanceado · Máximo) | `rumble`, `weak`/`strong`, `orcamento` | a força; o degrau multiplica a barra de cada motor |
| **microfone** · **alto-falante** · **fone** | `mic`, `speaker`, `jack` | o áudio do controle; o mic tem UM ato: ligar e ser ouvido no canal dele |
| Alto-falante do Controle N · Microfone do Controle N | `alto_falante_bt.nome_do_sink` (`hefesto_som_<hex6>`) · `canal_do_microfone.nome_do_canal` (`hefesto_mic_<hex6>`) | **o rótulo do nó na lista de som do SISTEMA**, um par por controle. Decisão de produto, 09/09 (*"4a"*): o número é o **assento** (P1…P4), como na tela — não o aparelho. O nome interno segue o aparelho e não muda de transporte; o rótulo segue o assento — e **acompanha a renumeração**, republicando o nó quando o assento anda (`dualsense_bt_audio.rotulo_envelheceu`, 20/09/2026; antes disso ele era a fotografia do assento de quando o nó nasceu, e o usuário ouviu dois deles trocados entre si). O rótulo espera o nó ficar em silêncio **e a rota de agora resolver** para mudar — republicar é derrubar e erguer, e derrubar sem saber se o nó volta tiraria o dispositivo debaixo do jogo —, então ele pode estar uma partida atrasado. **O endereço nunca entra no rótulo.** **E o rótulo leva o nome da Sony atrás — a FORMA A, decisão de produto de 23/09/2026:** «Alto-falante do Controle N (DualSense Wireless Controller)», igual para o microfone, os quatro controles, o USB e o BT. É o que um jogo procura: sob Proton o rótulo É o nome do alto-falante que o jogo lista. Quem monta é `vestido_de_dualsense.com_o_nome_da_sony` |
| Háptica do Controle N | `endpoint_de_haptica.nome_do_endpoint` (`alsa_output.usb-Sony_…_HEFESTOLUGAR<N>-00.HiFi__Speaker__sink`) | **o rótulo do endpoint de vibração na lista de som do SISTEMA**, um por LUGAR (P1 a P4), nos dois transportes: os quatro sobem com o primeiro DualSense da mesa. No BT a ponte lê o endpoint do lugar do controle; no USB um laço leva o endpoint do lugar à placa do próprio controle. É o nó que o JOGO acha sozinho para vibrar, e não a pessoa: não vira saída padrão. A forma A, igual aos dois de cima, decidida por delegação de produto em 24/09/2026, com o nome «Háptica do Controle N (DualSense Wireless Controller)». **Desde 28/09/2026 o nome e o rótulo são do LUGAR, e fixos** (A-HAPTICA-CHEGA-A-QUEM-ENTRA-DEPOIS-01): quem anda é o controle, e o número que muda troca o laço ou a ponte, nunca o endpoint — por isso o controle que chega com o jogo aberto cai num endpoint que o lançamento já registrou. Até 24/09 ele dizia `DualSense <hex6> (háptica)`, e até 28/09 o nome seguia o aparelho (`HEFESTO<hex6>`) e o rótulo renascia com o assento, só sem jogo aberto |
| **giroscópio** · **acelerômetro** · **touchpad** | `gyro`, `accel`, `touchpad`, `sensor_hub` | o movimento e o toque |
| **Mira Virtual** | `movimento`, `roteador_de_movimento`, o chip `mira` | o giro do controle vira o analógico direito do jogo; na Navegação, o cursor do computador. Por controle, nos quatro; no Modo Nativo o chip fica cinza |
| Navega o PC · Move o cursor · Só a janela (os estados do cartão antigo da aba Navegação; a aba de hoje diz **Os botões no computador** e **Permitir navegação**) | `a06_navegacao.linha_do_cartao`, `is_primary`, `move_o_cursor` | o que cada controle faz no computador. **Navega o PC** é o controle que o Hefesto lê para o mouse, o teclado e os gestos — um só. **Move o cursor** é quem não navega, com a Mira Virtual e o Giroscópio acesos na Navegação e o mouse movendo o cursor (`mouse_emulation.despachando`): o giro dele soma no mesmo cursor (A-MIRA-NA-NAVEGACAO-02, 25/09/2026). **Só a janela** é o resto: os analógicos andam só na janela do Hefesto |

## 2. O que o usuário escolhe

| na tela | na casa | o que é |
| --- | --- | --- |
| **Status: Ligado / Desligado** | `gamepad_emulation.enabled` | o Hefesto no meio, ou fora |
| **Modo**: *Sony DualSense* · *Xbox* · *Nintendo Pro* · *Steam Input* · *Navegação* · *Nativo* | `par_do_modo`, `modo_do_par`, `escolher_o_modo_unico`, `mode`, `gamepad_flavor` | como o controle chega ao jogo, **um só para todos os controles**, no cabo e no rádio, de P1 a P4 (D-2710-O-MODO-E-UM-SO-PARA-TODOS-OS-CONTROLES). O modo é o par (caminho, máscara): os três primeiros são de gamepad e mudam o desenho dos botões que o jogo mostra; o Nativo e o Steam Input não passam pelo controle virtual; a Navegação vira mouse e teclado. «Máscara» é só nome de casa: a tela não a mostra, e não há modo por controle |
| **Modo automático** | `modo-dos-controles`, `leds.modo`, `triggers.modo` | o jogo decide, e o estilo do perfil ajusta: o toque e o som na Jogar, a força na Vibração, a barra na Iluminação, o gatilho nos Gatilhos (D-0810-O-MODO-AUTOMATICO-E-O-PERSONALIZADO) |
| Modo imersão | extensão `imersao`, `hefesto-mod-imersao` | a extensão que já vem instalada: o jogo chega ao controle como no console, e o ajuste de cada jogo lê a cena e responde com vibração, gatilhos e luz (D-IMERSAO-ID). O nome vem do manifesto da extensão |
| **Experimental** | `07-lancadores.html`, `mods/` | a aba das extensões e dos lançadores de jogo |
| extensão · kit de quem faz extensão | `hefesto-mod.json`, `mods/`, `mods/kit/hefesto_mod.py`, `mod novo` · `mod validar` · `mod diario` | uma pasta com manifesto e um processo que fala com o Hefesto pela porta, com as permissões que quem usa aceitou. O kit é um arquivo só, só com a biblioteca padrão, que cada extensão copia sem mudar; o guia é `docs/usage/sua-primeira-extensao.md` |
| **perfil** · **Freestyle** (o padrão, o de fora do jogo) | `Profile`, `freestyle.json`, `active_profile` | o arquivo com o que o usuário tocou; **clicar já aplica e já grava** (D1/D2), e cinco coisas ficam globais (D3) |
| **Estilo de Jogo** | `estilos_de_jogo/` (receitas), motor a construir | gatilho + vibração + luz prontos para um tipo de jogo. **Não é perfil**: ação, aventura, corrida saem da lista de perfis (06/09) |
| **Nome do jogo** · **Quando** (o editor da aba Perfis) | `match`, `simple_match`, `steam_app_<id>` | quando o perfil entra sozinho: um jogo, uma janela, todos |
| atalho de inicialização | `hefesto-launch`, o wrapper, `LaunchOptions` | a linha que faz o jogo enxergar o controle pelo Hefesto; **reposta de carona** ao Salvar/Aplicar |
| **Steam Input** | `steam_input`, allowlist | o que a Steam põe entre o controle e o jogo; o Hefesto desliga e marca "este jogo não funciona" |

## 3. O que a tela responde

| na tela | na casa | regra |
| --- | --- | --- |
| piscada verde (~1,5 s no campo) | `hef-deu-certo`, `MS_DA_PISCADA` | "deu certo" sem palavra nova (03-Q4) |
| recado no cartão, laranja 30 s | `recusa`, `RuntimeError` do gesto | o aparelho NÃO recebeu; a frase é do dono do assunto |
| recado no cartão, verde 6 s | `sucesso` com `recado` | deu certo E há notícia (as duas metades: *o aparelho recebeu · o perfil não guardou*) |
| **AVISO** (o item da lista do exame, na aba Sistema) | `AVISOS_DA_TELA`, `ORDEM_DA_GRAVIDADE` | só o que pede ação; boa notícia não é aviso. A coluna Atenção saiu da Jogar em 07/09/2026 |
| apagado (botão cinza que ainda responde) | `.apagado`, `razoes_do_cinza` | "não dá para mexer agora", com a razão no `?`; nunca "está desligado" |
| **?** (a dica) | `title`, `data-hef-atributo="title"` | a explicação mora aqui; a tela não explica em linha |
| dizer as duas metades | `AS-DUAS-ABAS-FALAM-01` | quando meio ato deu certo, a frase diz o que deu e o que não deu |
| chip (a pílula de fundo cheio no rótulo) | `.selo-ativo`, `.rot .canal`, `.rot .selo-som` da `aba02` | um fato de UMA palavra que se lê de relance; a geometria é UMA declaração para os três, nunca cópia |
| **ATIVO** · **DESLIGADO** · **MUDO** (a pílula do alto-falante) | `mesa_viva.selo_do_alto_falante`, o mudo que o `♪` lê, e o volume | DESLIGADO só quando a pílula calou o `♪`; MUDO, no mesmo cinza e com o alto-falante cortado, quando o volume está em 0 (D-2811-A-PILULA-DIZ-MUDO-NO-VOLUME-ZERO; a rota não muda a pílula, D-2409-A-PILULA-FALA-DO-CANAL); canal parado é ATIVO, no cabo e no rádio. O sono do canal (`audio_saida.CANAL_ACORDADO` / `CANAL_DORMINDO`) é palavra da CASA e não vai à tela — ordem de produto, 23/09/2026 (O-ALTO-FALANTE-DIZ-ATIVO-01) |

**Proibido em texto de tela:** `env`, `vdf`, `uinput`, `hidraw`, `MAC`, `uniq`,
`wrapper_used`, `dedup`, "mesa", "janela do aplicativo", "linha de comando",
`reconciliad`, `compactada`,
qualquer frase que mande a pessoa procurar um botão ou uma janela que não
existe, e qualquer alarme sem medição (`frases_banidas.py`).

**ESTA LINHA É O DONO DA LISTA — 11/09/2026, F5-A-REGUA-LE-O-GESTO.** Até esta
data a lista era prosa: `frases_banidas.PALAVRAS_BANIDAS` tinha três palavras
e o glossário tinha onze proibições, e foi por essa fresta que `uinput`
sobreviveu na dica da Navegação. Agora as duas listas se medem uma contra a
outra, **nos dois sentidos**, em
`tests/unit/test_a_palavra_mesa_nao_chega_a_tela.py`. Palavra nova entra AQUI
primeiro; a tupla do módulo é a cópia que o produto instalado carrega, porque o
pacote não leva `docs/` junto. As duas últimas são raiz e não palavra inteira —
`reconciliad` cobre *reconciliados* e *reconciliadas* sem tocar o verbo
`reconciliar`, que é português vivo em código e em prosa (decisão de produto, 09/09,
JOGAR-02 §5). Os dois trechos de FRASE proibida continuam sem forma de palavra,
e por isso ficam de fora da conta.

## 4. A casa (não aparece na tela)

| termo | o que é |
| --- | --- |
| **piloto** | `interface/hefesto_vivo.py`: a janela GTK com o `WebKit2.WebView` que pinta o HTML dez vezes por segundo (**tique** = 100 ms) |
| **pacote** | `interface/pacotes/aNN_*.py`: o que cada aba manda ao piloto por tique, e os **gestos** que o usuário responde |
| **gerador** · **ensaio** · **publicado** | os geradores `aba01.py`…`aba10.py` de `interface/` escrevem `mockup/` (o ensaio, o que o usuário olha); `scripts/check_o_desenho_aprovado.py --publicar NN` leva a `interface/paginas/` (o produto). **Publicar é ato do usuário** |
| **campo** · **gesto** · **alvo** | `data-campo` (onde o piloto escreve), `data-gesto` (o que o clique chama), `data-hef-alvo` (como escreve: texto, classe, atributo, marcado…) |
| **dono** | o único lugar que sabe um fato ou uma frase; a tela LÊ do dono, nunca redigita |
| **motor** | `app/actions/*`, `daemon/` e os donos em `interface/` (`janela`, `cartao_do_controle`, `logica_do_mapa`): o que a tela lê e chama. A janela GTK saiu inteira em 02/10/2026 |
| **portão** · **régua** · **mordida** | `scripts/portoes.sh` (a lista é a do `--listar`, nunca um número escrito); um teste; arrancar a cura e ver a régua reprovar |
| **lápide** · **nota datada** · **fato substituído** | decisão medida que caducou ganha data; número errado é trocado em todos os lugares |
| **estado** de uma sprint | `aberta` (vale e se despacha) · `feita` (entrou, com prova) · `absorvida` (o que falta vive em outro lugar) · `caducou` (a premissa morreu). Está no frontmatter; `check_colisao_de_sprints.py --abertas` é a lista viva |
| **sprint** · **onda** · **leva** · **costura** | uma posse de arquivos com passos e mordidas; sprints paralelas por posse; a leva é o dia; costurar é integrar na árvore de integração da leva (`integra/<leva>`) |
| **a tela do usuário** | uma só. Toda janela de teste nasce `--oculta` ou no workspace `OS` |

## 5. Como este arquivo se mantém

* termo novo na tela → linha aqui antes, com o dono;
* termo que o usuário recusou → some da tela em TODOS os lugares no mesmo dia
  (`scripts/check_regua_de_tela.py` e `frases_banidas.py` são os portões
  que já existem). **A palavra "mesa" ENTROU em 06/09/2026**
  (A-PALAVRA-MESA-SAI-01): a palavra mora em `frases_banidas.PALAVRAS_BANIDAS`,
  numa tupla à parte porque palavra se casa por BORDA — `"mesa" in texto` casa
  com *remessa* e com todo nome que a carrega. A régua é
  `tests/unit/test_a_palavra_mesa_nao_chega_a_tela.py`, e o instrumento para
  procurar a próxima é `interface/olhar.py --palavra <palavra>`. **O nome
  interno não se toca** — a borda ignora o que está colado a `-`, `_` ou `.`, e
  o que está dentro de `<code>` é identificador, não palavra de tela;
* o que a tela CITA de outro programa é identificador, como o `<code>`: o
  registro do serviço da aba Sistema traz as linhas do daemon com as chaves
  dele (`mac=`, `uniq=`), e quem o mostra o registra como citação
  (`frases_banidas.citar`), que o funil do piloto não lê (28/09/2026). A
  frase do produto no mesmo campo continua lida;
* o portão `acentuacao` vale aqui como em todo lugar.
