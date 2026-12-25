# Como o controle chega ao jogo

A aba **Jogar** decide como o jogo enxerga os controles. São duas escolhas: o
Status e o Modo. O modo vale para todos os controles de uma vez, no cabo e no
rádio, do jogador 1 ao 4. Para o que funciona em cada jogo, veja
[jogos-e-mascaras.md](jogos-e-mascaras.md).

## Status

- **Ligado**: o Hefesto cuida da luz, da vibração, dos gatilhos e do número de
  cada jogador, e escolhe como o jogo vê o controle.
- **Desligado**: o jogo fala direto com o controle, e quem conta os jogadores
  passa a ser o jogo.

Desligar não para o serviço; para isso, use a aba Sistema.

## Modo

| Modo | O que o jogo recebe |
|---|---|
| **Sony DualSense** | um DualSense virtual, pelo canal próprio do DualSense. É o DualSense comum, que todo jogo conhece, e vira DualSense Edge só no jogo que pede o Edge |
| **Xbox** | o controle pelo canal comum, o mesmo do controle de Xbox |
| **Nintendo Pro** | o controle pelo canal do Pro Controller |
| **Nativo** | o controle físico, sem o Hefesto no meio |
| **Steam Input** | os comandos pela Steam; a luz, os gatilhos e o número do jogador ficam com o Hefesto |
| **Navegação** | nenhum gamepad: o controle vira mouse e teclado do computador |

O Hefesto tenta os modos na ordem da lista e fica no primeiro que funciona
naquele jogo, e o perfil do jogo guarda o que deu certo. O **PS + R3** passa
ao modo à direita na barra da aba Jogar (Sony DualSense, Xbox, Navegação, Nativo, Steam
Input, Nintendo Pro e de volta ao Sony DualSense), sem sair do jogo, nos controles todos
(ver [hotkeys.md](hotkeys.md)).

O modo escolhido na janela, no PS + R3 ou no perfil ativado à mão vale na hora,
com o jogo aberto ou não. Os controles virtuais de todos os jogadores são
recriados juntos, do P1 ao P4, e ninguém troca de número. Alguns jogos só leem
os controles quando abrem, e esses pedem para reabrir. O perfil que entra
sozinho pela janela em foco não mexe nos controles no meio do jogo: ele espera o
jogo fechar. Cor, brilho, gatilho, vibração e microfone mudam na hora, em
qualquer modo.

O modo salvo num jogo entra quando ele abre e continua valendo depois que ele
fecha, junto com o perfil dele, inclusive quando o computador liga de novo. Ao
abrir outro jogo, entram o perfil e o modo dele. O jogo sem perfil ou sem modo
salvo abre no modo escolhido para o computador, nunca no do jogo anterior.

No Modo Nativo, o jogo fala direto com o DualSense. É para jogos que já tratam o
controle sozinhos.

## O que o jogo vê em cada modo de gamepad

O modo diz que controle o jogo vê, e vale para todos os controles:

- **Sony DualSense**: △ ○ ✕ ▢;
- **Xbox**: Y B A X;
- **Nintendo Pro**: X A B Y, com ZL, ZR, menos e mais.

O modo muda o desenho dos botões que o jogo mostra; o controle na sua mão continua
o mesmo. Não há modo por controle: trocar o modo, na aba Jogar ou pelo **PS + R3**,
troca o dos quatro, e o perfil ativo guarda o modo escolhido.

No DualSense Edge, os dois botões traseiros e os dois Fn entram na troca de
botões e chegam ao jogo em todo modo de gamepad, como botões extras ou atalhos.

Fora do Modo Nativo, o jogo vê só o controle virtual: o físico fica escondido
dele, para não aparecer duas vezes. Na Navegação, o jogo não vê gamepad nenhum
até um modo de jogo subir.

## O Modo Freestyle

Ligado, o perfil ativo continua valendo quando você abre outro jogo. Desligado,
o Hefesto volta a escolher o perfil de cada jogo quando ele abre.

## Vários jogadores

Com dois ou mais DualSense, cada controle vira um jogador, com um controle
virtual próprio e a luz de jogador de 1 a 4. O número é guardado pela
identidade do controle: ligar de novo, no cabo ou no rádio, devolve o mesmo
número.

Quando um controle sai, o lugar dele fica guardado por trinta segundos, e os
outros não trocam de número nesse tempo. Com um jogo aberto, o prazo para: o
controle virtual de quem saiu espera parado até o jogo fechar, e ninguém troca
de número durante a partida. Sem jogo, passado o prazo, a fila se fecha: quem
estava atrás sobe um número.

O controle Nintendo Pro e o 8BitDo recebem luz de jogador própria, mas chegam
ao jogo como o controle que já são, sem controle virtual (ver
[troubleshooting-8bitdo.md](troubleshooting-8bitdo.md)).

## O touchpad

Em qualquer modo, o touchpad move o cursor do computador, como faz com o
controle ligado sem o Hefesto, e o clique dele é clique de mouse. Dentro do
jogo, o touchpad chega pelo controle virtual. O mouse do modo Navegação é outro
caminho: ele move o cursor pelo analógico esquerdo.

## A vibração

A força escolhida na aba Vibração vale para a vibração do jogo e para a do
Testar. No Modo Nativo não há controle virtual, e a vibração do jogo vai direto
ao controle, sem passar pela força escolhida.

A vibração que o jogo liga dura enquanto ele a mantiver. Quando o jogo fecha,
trava ou deixa de ler o controle, o Hefesto a solta, e o controle para de
vibrar.

## As Opções de Inicialização da Steam

O instalador põe o `hefesto-launch` nas Opções de Inicialização dos jogos da
Steam, com a Steam fechada. É ele que esconde o controle físico e entrega o
virtual. Num jogo novo, o vigia do Steam Input põe as opções sozinho quando a
Steam fecha ([instalacao.md](instalacao.md)).
Com o serviço parado, o `hefesto-launch` só abre o jogo, sem esconder nada: no
pior caso o jogo vê o controle duas vezes, e nunca nenhuma.

O instalador também desliga o Steam Input dos jogos (`--keep-steam-input`
preserva).
