# Atalhos no controle

O Hefesto reconhece combinações com o botão PS. As combinações valem com o jogo aberto e
sem largar o controle.

**O PS e as combinações valem em qualquer um dos quatro controles.** O modo é um
só para todos: o PS + R3 no controle do jogador 3 troca o modo dos quatro. Na
Navegação, o cursor do PC continua um só, e todo controle o move, rola e clica; as teclas
da aba Navegação também valem em todos os controles. No Nativo e no Steam
Input só o PS + R3 vale, a porta de volta pelo controle, e o PS + Triângulo, com a janela do
Hefesto na frente.

## Os gestos

| Gesto | O que faz |
|---|---|
| PS + direcional para cima | próximo perfil |
| PS + direcional para baixo | perfil anterior |
| PS + R3 | o modo à direita na barra da aba Jogar, em todos os controles: Sony DualSense, Xbox, Navegação, Nativo, Steam Input, Nintendo Pro e de volta ao Sony DualSense |
| PS + L3 | livre: nada de fábrica; a aba Navegação lhe dá uma ação |
| PS + Options | pausa e devolve o mouse e o teclado do controle |
| PS, segurado sozinho por 2 segundos e solto | abre o Hefesto; a aba Navegação lhe dá outra ação, a mesma em todo perfil |
| o botão de «Ligar e desligar com» de uma extensão | liga e desliga a extensão, em qualquer controle, sem o aperto chegar ao jogo |
| PS + Triângulo | trava ou destrava a navegação dos controles na janela do Hefesto, com a janela na frente |
| PS + Triângulo | trava ou destrava a navegação dos controles na janela do Hefesto, com a janela na frente; com a janela atrás, os dois botões seguem para o jogo |
| PS, sozinho | abre o Hefesto, com nenhum jogo aberto; a aba Navegação lhe dá outra ação ou uma tecla, a mesma em todo perfil |
| L3 / R3, no modo Navegação | abre / fecha o teclado na tela |
| botão do microfone | liga e desliga o microfone daquele controle |

Os dois botões de uma combinação contam juntos se chegarem em até 0,15 s. O toque
no PS sozinho só age quando você o solta sem ter feito combinação nenhuma, então um
PS + direcional nunca abre o Hefesto.

Comece pelo PS. Com o L3 ou o R3 afundado antes do PS, o teclado na tela abre
antes de a combinação valer. Afundar os dois analógicos com o PS dispara um
gesto só.

## A cor que confirma

O PS + R3 pisca a barra de luz três vezes na cor do que ficou, em todos os
controles, e a barra volta à cor do perfil em seguida.

| Cor | Modo |
|---|---|
| rosa | Sony DualSense |
| verde claro | Xbox |
| laranja | Navegação |
| branco | Nativo |
| azul claro | Steam Input |
| roxo | Nintendo Pro |

O Steam Input vale para o jogo aberto: sem jogo aberto, o PS + R3 pisca o azul
claro duas vezes e segue para o Nintendo Pro. No Nativo a Steam não mexe no
controle daquele jogo; no Steam Input é a Steam quem o lê.

Com um jogo aberto, dois pulsos vermelhos vêm antes da troca. O modo novo vale na
hora: os controles virtuais de todos os jogadores são recriados juntos, do P1 ao
P4, com os mesmos números, e alguns jogos só os reconhecem reabrindo.
Dois pulsos vermelhos e um longo dizem que a troca não aconteceu.

Num jogo que ainda não achou o modo que funciona, o PS + R3 também diz ao
Hefesto que o modo de agora não serve: ele passa para a próxima tentativa, e o
modo que ficar de pé é guardado no perfil do jogo.

## O botão PS sozinho

De fábrica, o PS sozinho abre o Hefesto. A linha do PS, na aba Navegação, tem duas
seções: «Tocar», que troca isso por outra ação ou por uma tecla, e «Segurar», a ação do PS
segurado. A escolha é uma só para o computador: vale igual em todo perfil, em qualquer
controle. Com um jogo aberto, no Modo Nativo e no modo jogo, tocar o PS não faz a ação nem
digita a tecla.

Nota de 26/12/2026: a tecla do PS morava em cada perfil. Quem já tinha uma segue com ela,
agora no computador; o arquivo do perfil não muda, e a tecla escrita nele não vale mais.

Enquanto ninguém escolheu nada nessa linha, o campo `ps_button_action` também manda:

- `fabrica` (o padrão): o de fábrica, abrir o Hefesto;
- `steam`: abre a Steam, ou traz a janela da Steam para a frente;
- `none`: não faz nada;
- `custom`: roda o comando de `ps_button_command`, uma lista de argumentos
  (nunca uma linha de shell). Por exemplo,
  `["xdg-open", "steam://open/bigpicture"]` abre o Big Picture.

Para mudar sem reiniciar o serviço, use o método `daemon.reload` do socket do
Hefesto (a mudança vale até o serviço reiniciar):

```bash
echo '{"jsonrpc":"2.0","id":1,"method":"daemon.reload",
       "params":{"config_overrides":{"ps_button_action":"none"}}}' \
  | nc -U "$XDG_RUNTIME_DIR/hefesto-dualsense4unix/hefesto-dualsense4unix.sock"
```

Pelo Bluetooth, segurar o PS sozinho por uns 5 segundos faz o próprio controle se
desligar, e só ele; pelo cabo ele continua ligado. Nota de 05/12/2026: medido em
21/11/2026, o controle encerrou a conexão de 5,04 a 5,06 segundos depois do aperto,
nas quatro vezes, sem pedido do Hefesto. O desligar pelo Hefesto, que viria aos 10
segundos, nunca chegou a agir, porque o controle já tinha saído; ele ainda espera a
medida no aparelho.

Segurar o PS sozinho por 2 segundos e soltar faz a ação da seção «Segurar»: de fábrica,
abrir o Hefesto. Com «Suspender mouse e teclado» ali, o gesto pausa o mouse e o teclado que o
controle faz no computador, como o PS + Options, e fazer de novo devolve: é a saída de
emergência que se faz com uma mão só, em qualquer controle. A ação vem ao soltar, entre os 2 e
os 5 segundos; quem segura o PS até o controle se desligar pelo Bluetooth (perto dos 5
segundos) não faz nada. Soltar antes dos 2 segundos, ou apertar outro botão com o PS já
apertado, também não; o toque curto no PS segue fazendo a ação dele. O controle que acabou de
ligar com o PS apertado não faz nada até o PS ser solto. Com um jogo aberto, o PS segurado só
faz as saídas: suspender o mouse e o teclado, o próximo modo e sair do modo jogo; o resto fica
com o jogo. Nos modos Nativo e Steam Input só o próximo modo e sair do modo jogo valem.

Nota de 31/12/2026: até aqui o PS segurado pausava o mouse e o teclado, sem linha na tela.
Quem quer a pausa de volta a escolhe em «Segurar»; o PS + Options segue pausando.

## O atalho de uma extensão

A extensão com a linha «Ligar e desligar com» (o Auto-clique, por exemplo) liga e desliga pelo
botão gravado ali, em qualquer um dos quatro controles, pelo cabo ou pelo Bluetooth, e o aperto
não chega ao jogo. No «Aperto longo», o atalho age com o botão ainda segurado, quando passa o
«Segurar conta após» do perfil; soltar antes disso entrega ao jogo um toque, um instante
depois. No «Aperto curto», o atalho age ao soltar, e o botão fica só para ele. Outro botão
apertado no mesmo aperto (também um que já estava segurado, solto e apertado de novo) cancela
o atalho, e o botão segue ao jogo; o controle que acabou de ligar com o botão
apertado não o dispara até soltá-lo.

No PS, só o aperto longo vale, e o PS segue ao jogo como em todo gesto dele (os outros botões
do gesto é que se calam). O atalho age entre 0,7 e 1,5 segundo: no maior entre o
«Segurar conta após» e o toque curto do PS, e nunca a menos de meio segundo dos 2
segundos do PS segurado. O toque curto segue fazendo a ação dele. Segurar o PS até lá faz os dois, o
atalho primeiro e a ação de «Segurar» ao soltar, e a extensão termina desligada; segurado por 5
segundos ou mais, a ação de «Segurar» não vem, e a extensão termina desligada do mesmo jeito. Nos
modos Nativo e Steam Input o atalho fica calado.

## O PS + Options

Pausa o mouse e o teclado que o controle emula, e o mesmo gesto os devolve. Os
atalhos de perfil continuam valendo durante a pausa. Uma notificação confirma
cada troca. A pausa dura até o serviço reiniciar; para guardá-la num perfil,
use o interruptor da aba Navegação e o Salvar Perfil.

Pelo socket, o estado está no campo `emulation_suppressed` de `daemon.status`,
e `daemon.emulation.suppress` alterna.

## O teclado na tela

No modo Navegação, o L3 abre e o R3 fecha o teclado na tela do sistema: `wvkbd`
numa sessão Wayland, `onboard` no X11. O instalador instala o certo; sem nenhum
dos dois, o L3 avisa na tela. É o único jeito de digitar texto pelo controle.
Quando o L3 não abre nada, veja «O L3 não abre o teclado na tela» em
[troubleshooting.md](troubleshooting.md).

## As variáveis de ambiente

O serviço não lê arquivo de configuração para os atalhos. Na subida, ele lê uma
variável de ambiente que é escolha de quem usa:

- `HEFESTO_DUALSENSE4UNIX_KEYBOARD_EMULATION`: `0` desliga o teclado emulado. A
  escolha feita na aba Navegação vence esta variável.

As outras variáveis que o serviço lê são de ensaio e de diagnóstico, e não são
promessa de uso.

Para o serviço ler a variável, ponha-a no ambiente do systemd do usuário e
reinicie o serviço:

```bash
systemctl --user set-environment HEFESTO_DUALSENSE4UNIX_KEYBOARD_EMULATION=0
systemctl --user restart hefesto-dualsense4unix.service
```
