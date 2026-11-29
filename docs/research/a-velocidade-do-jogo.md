# A velocidade do jogo: o estudo antes de qualquer ajuste

Estudo de 29/11/2026. Pergunta: há um caminho de fora do jogo que desacelere o jogo sem quebrar o jogo, para quem
não acompanha o ritmo dele? Enquanto o estudo não medir um caminho que não quebre, o produto não ganha ajuste, nem
campo no perfil, nem controle na tela.

Não confundir: «Velocidade do jogo» na calibração dos sensores é a sensibilidade da câmera com o analógico (graus
por segundo do giroscópio). Não mexe no relógio do jogo e não é objeto deste estudo.

Procedência de cada afirmação: `medido` (comando rodado nesta máquina, dito na linha), `conhecimento-geral` (o
que se sabe do programa, sem fonte aberta nesta sessão: vale como hipótese a medir) ou `a-medir`.

## O que a máquina de testes tem (medido em 29/11/2026, `command -v`, `flatpak list`, `ls ~/Jogos`)

- Ausentes: `gamescope`, `libfaketime`/`faketime`, `retroarch`, `dolphin-emu`, `pcsx2`.
- Presentes: `mangohud`, `steam`, `umu-run`, o Proton GE (`compatibilitytools.d`), um emulador de PS4 em
  `~/Jogos/shadps4` e jogos de Proton em `~/Jogos`.
- O produto não tem hoje campo de perfil, mensagem IPC nem controle de tela que mude o ritmo de um jogo
  (`git grep` por `game_speed`, `ritmo_do_jogo` e `desacelerar` em `src/` e `mockup/`: nada).

## Emulador

Medida: a-medir

- `conhecimento-geral`: os emuladores trazem a velocidade como ajuste próprio (percentual de emulação, atalho de
  câmera lenta). É o único caminho que muda o relógio por dentro do programa, com som e física acompanhando.
- O que se quer saber: o ajuste existe no emulador instalado (o de PS4), quanto vai de 100 % a
  50 % sem estourar o som, e se o controle do Hefesto alcança o atalho sem gesto novo.
- Roteiro: abrir o emulador instalado com um jogo, pôr 50 % e anotar som (corta, afina ou segue), a física e o
  tempo de resposta do botão. Um jogo, um número.

## Proton

Medida: a-medir

- `conhecimento-geral`: o Proton não tem ajuste de velocidade. De fora só há relógio falso do processo
  (biblioteca que troca `clock_gettime` e o contador de alta resolução), com risco de dessincronizar som, física e
  rede do jogo. Jogo com passo fixo de física e vsync reage de modo diferente de jogo com passo variável.
- O que se quer saber: se o relógio falso, no Proton GE desta máquina, desacelera um jogo sem travar a abertura e
  sem tirar o som de sincronia.
- Roteiro: com a biblioteca de relógio falso instalada por quem coordena, rodar um jogo de Proton pelo `umu-run`
  com fator 0,5 e anotar abertura, som, física e entrada do controle. A Steam nunca abre do nosso shell: o jogo vai
  pelo `umu-run`, num lar de mentira.

## Nativo

Medida: a-medir

- `conhecimento-geral`: um jogo nativo de Linux aceita o mesmo relógio falso por `LD_PRELOAD`, e o compositor
  (`gamescope`) não traz fator de tempo. Engine com passo fixo ou com som em fio próprio perde a sincronia.
- O que se quer saber: o mesmo que no Proton, num jogo nativo.
- Roteiro: um jogo nativo da biblioteca, relógio falso a 0,5, as mesmas quatro anotações.

## O que decide

- Um caminho que ganhe `medido` com som, física e entrada intactos vira ajuste, e só então nasce a régua do
  ajuste e o desenho da tela.
- Sem nenhum caminho `medido` sem quebra, o estudo fecha dizendo que o ajuste não existe de fora do jogo, e a
  acessibilidade fica com o que o jogo e o emulador já oferecem.
- Valeria para todo jogador de P1 a P4, cabo e rádio: o ajuste, se existir, é do jogo e não de um controle; nada
  decide por um transporte.
