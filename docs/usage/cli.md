# A linha de comando

A referência da linha de comando `hefesto-dualsense4unix`. Todo subcomando
aceita `--help`, e `hefesto-dualsense4unix --install-completion <shell>`
instala o completar pelo Tab no bash e no zsh.

## Resumo

| Comando | O que faz |
|---|---|
| `version` | a versão instalada |
| `status` | o perfil em vigor e uma linha por controle (`--json`) |
| `doctor` | o diagnóstico (`--fix`, `--fix-safe`, `--quiet`, `--perfis`, `--json`) |
| `battery` | a bateria de cada controle (`--json`) |
| `basico <etapa>` | a conferência do aparelho, por etapa: `retrato`, `sessao`, `eixos` e `entrada` só leem; `saidas`, `som` e `haptica` escrevem no controle e devolvem o que havia |
| `led --color …` | a cor da barra de luz (`--brightness` opcional) |
| `mouse on/off/status` | o controle como mouse e teclado |
| `profile list/show/activate/create/delete/apply/save` | os perfis |
| `profile historico/restore` | as versões guardadas de um perfil, e a volta |
| `profile comunidade <appid>` | traz o perfil que a comunidade confirmou para um jogo da Steam sem perfil feito aqui |
| `daemon start/stop/restart/status/pause/resume/enable/disable/install-service/uninstall-service` | o serviço |
| `gamepad on/off/status` | o controle virtual |
| `gamepad mask <sabor>` | o modo de todos os controles |
| `freestyle on/off/status` | o Modo Freestyle |
| `rumble policy/passthrough/provar` | a intensidade da vibração, o repasse do jogo e a prévia do «Do estilo» |
| `gamepad steam-input list/remove` | os jogos com o Steam Input ligado |
| `native on/off/status` | o Modo Nativo |
| `coop on/off/status` | os jogadores; o `off` diz que o co-op fica sempre ligado e sai com `2` |
| `controller list/target` | a quem os comandos de saída se aplicam |
| `mic …` | o microfone do controle |
| `speaker …` | o alto-falante e o fone do controle |
| `esquecer-controles` | esquece os controles, como numa máquina nova, e os devolve |
| `limpar [--seco]` | mostra e apaga o que o produto baixou e não usa mais (obra e fontes das receitas, Proton fora de uso) |
| `mod instalar/de-fabrica/atualizar/voltar/listar/permissoes/ligar/desligar/sem-caixa/remover` | as extensões ([README](../../README.md#extensões)); `de-fabrica` traz as que o instalador traz, `voltar <id>` devolve a versão de antes da atualização, com as permissões e as opções de então, e `sem-caixa` deixa uma extensão rodar sem caixa quando falta o bwrap, por escolha de quem usa |
| `mod novo/validar/diario/desenhar/ensaio` | o kit de quem faz extensão: `novo <id>` cria a pasta de uma extensão que já abre, `validar [pasta]` confere a pasta como o instalador a confere, `diario <id>` mostra o que a extensão registrou, `desenhar [pasta] --saida <arquivo>` escreve a janela que ela ganha na tela, e `ensaio [pasta] --socket <caminho>` abre a porta com controles de mentira, sem o serviço ([o guia](criar-extensao.md)) |
| `mod de-fabrica --de-novo <id>` | traz de novo a extensão de fábrica que foi removida; o boot não a traz sozinho |
| `metrics ligar/desligar` | as métricas Prometheus (desligadas por padrão, valem na próxima subida do serviço) |
| `tripode listar/repetir/rodar` | o que o produto prova e com que recibo, e o roteiro para repetir um defeito, em JSON; o `rodar` recusa e sai com `76` |
| `tui` / `tray` | a interface de terminal / o ícone da bandeja |

Os instrumentos `test`, `lightbar-reset` e `player-leds` estão no fim da página.

## `led`

```bash
hefesto-dualsense4unix led --color '#ff8800' --brightness 50   # ou --color '255,136,0'
```

Com o serviço rodando, o pedido vai por ele e os perfis continuam valendo; com
o serviço parado, vai direto ao controle. O `--brightness` vai de 0 a 100 e
escala a cor.

## `mouse`

```bash
hefesto-dualsense4unix mouse on --speed 8 --scroll-speed 3
hefesto-dualsense4unix mouse off
hefesto-dualsense4unix mouse status --json
```

`--speed` vai de 1 a 12 e `--scroll-speed` de 1 a 5. Sai com `1` quando o
serviço não ligou o mouse, `2` quando recusou o pedido e `3` com o serviço
parado.

## `profile`

```bash
hefesto-dualsense4unix profile list         # --json para scripts
hefesto-dualsense4unix profile show <nome>
hefesto-dualsense4unix profile create <nome> [--match-class X] [--match-exe X] [--match-regex …] [--priority N] [--fallback]   # perfil enxuto: gatilho, luz e vibração herdam o computador
hefesto-dualsense4unix profile create <nome> --manual      # só entra pela janela ou pelo activate
hefesto-dualsense4unix profile delete <nome> --yes
hefesto-dualsense4unix profile activate <nome>
hefesto-dualsense4unix profile apply --file rascunho.json   # confere, salva e ativa
hefesto-dualsense4unix profile save <novo_nome> --from-active
```

O `apply` confere o arquivo contra o formato do perfil antes de salvar; com
`--no-save`, só ativa um perfil que já existe. O `save --from-active` copia o
perfil ativo com outro nome.

### O histórico

Cada vez que um perfil é gravado (ou apagado), a versão anterior vai para
`~/.config/hefesto-dualsense4unix/profiles/.historico/<nome>/`. Ficam as dez mais
novas, a primeira de cada um dos catorze dias mais recentes que têm gravação e
tudo o que foi gravado nos últimos sete dias, até quinhentas versões por perfil.

```bash
hefesto-dualsense4unix profile historico <nome>
hefesto-dualsense4unix profile restore <nome>                   # volta à versão de antes da última gravação
hefesto-dualsense4unix profile restore <nome> --em <carimbo>    # volta a uma versão específica
```

O `restore` guarda a versão atual antes de substituí-la, então restaurar por
engano também tem volta. Uma versão que não passa na conferência do formato
aparece como ilegível e não volta ao disco.

## `daemon`

```bash
hefesto-dualsense4unix daemon start      # em primeiro plano, sem o systemd
hefesto-dualsense4unix daemon stop       # systemctl --user stop
hefesto-dualsense4unix daemon restart
hefesto-dualsense4unix daemon status
hefesto-dualsense4unix daemon pause      # o serviço para de despachar e continua vivo
hefesto-dualsense4unix daemon resume
hefesto-dualsense4unix daemon disable    # para e tira do início automático
hefesto-dualsense4unix daemon enable
```

Não existe `daemon reload` na linha de comando; o método `daemon.reload` do
socket está em [hotkeys.md](hotkeys.md).

## `gamepad`

```bash
hefesto-dualsense4unix gamepad on --flavor xbox   # ou dualsense, ou nintendo
hefesto-dualsense4unix gamepad off
```

### `gamepad mask`

```bash
hefesto-dualsense4unix gamepad mask xbox      # ou dualsense, ou nintendo
```

O modo é um só para todos os controles; o comando não tem opção. Sai com `1`
quando o modo pedido não subiu.

### `gamepad steam-input`

Os jogos em que o Steam Input fica ligado. Marcar é na janela (o chip «Steam
Input» da aba Jogar, ou a caixinha do perfil na aba Perfis); a linha de comando
lista e desmarca:

```bash
hefesto-dualsense4unix gamepad steam-input list
hefesto-dualsense4unix gamepad steam-input remove 2111190      # pelo número do jogo
hefesto-dualsense4unix gamepad steam-input remove 'mullet'     # ou por parte do nome
```

Ver [jogos-e-mascaras.md](jogos-e-mascaras.md).

## `coop` e `controller`

`coop on` refaz a numeração dos jogadores agora, e `coop status` conta os
jogadores do Hefesto e os controles conectados. Cada DualSense conectado é um
jogador; o co-op local fica sempre ligado, e `coop off` diz isso e sai com `2`.
Controles de outras marcas entram na conta dos conectados, e não na dos
jogadores.

`controller list` mostra os controles (`--json` para scripts, `--external` para
incluir os de outras marcas), e `controller target <n|all>` escolhe a quem os
comandos de saída (luz, vibração, gatilhos) se aplicam.

## `freestyle`

```bash
hefesto-dualsense4unix freestyle on       # o perfil do Freestyle vale para todo jogo
hefesto-dualsense4unix freestyle off      # devolve a escolha de antes
hefesto-dualsense4unix freestyle status   # --json para scripts
```

É o botão «Modo Freestyle» da aba Jogar. Sai com `1` quando o serviço não deixou
o modo como foi pedido.

## `rumble`

```bash
hefesto-dualsense4unix rumble policy balanceado    # economia | balanceado | max | auto
hefesto-dualsense4unix rumble policy custom 0.7    # multiplicador de 0 a 2
hefesto-dualsense4unix rumble passthrough on       # devolve a vibração ao jogo
hefesto-dualsense4unix rumble provar <uniq>        # a prévia do «Do estilo» no gatilho
```

A política vale para todos os controles. `passthrough on` solta a vibração que
foi fixada à mão (`--uniq` solta só a de um controle); o `off` não muda nada no
serviço e diz isso. `provar` toca uma vez, no gatilho daquele controle, o padrão
que o estilo do perfil ativo pede, como o «Testar» da aba Vibração com o «Do
estilo»; sai com `2` e diz o porquê quando não há o que tocar.

## `mic`

| Ações | O que fazem |
|---|---|
| `on`, `off`, `status` | a política do sistema de som para o microfone do controle, no cabo |
| `promote`, `demote` | torna o microfone do controle a entrada padrão, ou devolve a escolha ao sistema |
| `mute`, `unmute`, `release` | o mudo do próprio controle, o mesmo do botão. `release` devolve o botão ao controle |
| `led-on`, `led-off`, `led-release` | a luz do botão do microfone: acesa diz que o microfone está vivo. `led-release` devolve a luz ao driver |
| `canal on`, `canal off` | o ato inteiro do microfone do controle: o canal no sistema e o mudo do próprio controle, como o botão da tela |
| `volume <0-100>` | o volume da captura do microfone |
| `bt`, `bt-status` | a ponte do microfone pelo Bluetooth, e o seu diagnóstico ([bluetooth.md](bluetooth.md)) |

```bash
hefesto-dualsense4unix mic canal on --uniq <endereço>
hefesto-dualsense4unix mic volume 60
```

Com vários controles, `--uniq <endereço>` escolhe o controle das ações de mudo,
de luz, de `canal` e de `volume`.

## `speaker`

```bash
hefesto-dualsense4unix speaker volume 60   # também: status, mute, unmute, release
```

É um volume só para o alto-falante e o fone do controle, e exige o serviço. O
controle não informa o volume dele, então o Hefesto passa a mandá-lo a partir da
primeira escrita; `release` devolve o volume ao controle. `mute` precisa de um
volume já escrito. `--uniq` escolhe o controle.

## `doctor`

`doctor` confere a instalação de ponta a ponta; `--fix` corrige o que puder.
Sai com `0` quando tudo está certo, `1` com algum aviso e `2` com alguma falha.
Um serviço que atende e não responde conta como falha, e o serviço habilitado e
parado também. Os demais comandos que
falam com o serviço esperam no máximo o prazo do método e dizem «sem resposta a
tempo», com `1`; sem controle ao alcance, `battery` e `test led` dizem «nenhum
controle ao alcance» e saem com `1`. O terminal só mostra avisos e erros do
diário; `HEFESTO_DUALSENSE4UNIX_LOG_LEVEL=DEBUG` traz o resto.
`status` e `battery` mostram um controle por linha, pelo número, pela cor do
plástico, pelo transporte e pela carga; com `--json`, sem controle, a lista sai vazia
e o código é `0`. `doctor --quiet` não imprime o que está certo em nenhum bloco, e
`doctor --json` imprime os blocos em Python como lista de `bloco`, `tag` e
`mensagem` (o `doctor.sh` e o `--fix-safe`, que falam em texto, ficam de fora).
O bloco «casos conhecidos» lê o registro do serviço desde a última subida: o defeito
reconhecido sai como aviso, com o número (`caso-001`, o `id` no `--json`), a frase e o
que fazer. Sem nenhum, diz desde quando mede; sem controle ligado, que ninguém mediu.
A interface de terminal (`tui`) mantém uma conexão com o serviço e mostra os
valores vivos de cada controle.
`doctor --perfis` só confere os perfis entre si (um perfil geral vencendo o de
um jogo, prioridades empatadas) e sai com `1` quando acha algo grave. Ele avisa e
não reescreve arquivo nenhum.

## `tripode`

```bash
hefesto-dualsense4unix tripode listar
hefesto-dualsense4unix tripode repetir                               # do último começo do serviço até agora
hefesto-dualsense4unix tripode repetir --ate 2026-12-28T21:30:00     # até o instante do defeito
```

Responde em JSON e só lê o que o Hefesto já guardou: não fala com o serviço, não cria
controle e não grava arquivo. `listar` traz cada chave do produto com o estado e os
recibos das provas: `Falta` é sem prova, `Pronto` é provado com o controle de teste e
`Fiel` é provado também com o controle de verdade. `repetir` tira do registro de
estímulos o roteiro do que aconteceu com os controles; `--registro` lê outro arquivo, e
`--diario` traz também os eventos do diário naquele trecho. Quando não há o que ler, a
resposta traz `erro` e o comando sai com `2`. `rodar` recusa e sai com `76`: rodar
cenário pede a árvore de quem desenvolve.

## Códigos de saída

| Código | Quando |
|---|---|
| `0` | o pedido foi atendido |
| `1` | o serviço não respondeu a tempo, ou nenhum controle recebeu o pedido |
| `2` | o serviço recusou o pedido, ou o comando recebeu argumento que não serve |
| `3` | o serviço está parado |
| `76` | o produto instalado não faz isso (`tripode rodar`) |

Com o serviço parado, todo comando que precisa dele diz a mesma frase, «O serviço do
Hefesto está parado. Suba com `hefesto-dualsense4unix daemon start`.», e sai com `3`.
Os que têm leitura ou aplicação direta no controle (`status`, `battery`, `test`,
`profile activate`) seguem direto ao controle nesse caso.

## `esquecer-controles`

Faz o Hefesto esquecer os controles, como numa máquina nova, e os devolve
depois. Ver [esquecer-os-controles.md](esquecer-os-controles.md).

## Instrumentos

Estes servem para medir, e não para configurar: não gravam nada em perfil, e a
próxima troca de perfil passa por cima.

```bash
hefesto-dualsense4unix test trigger --side right --mode Rigid --params '5,200'
hefesto-dualsense4unix test led --color '#ff0000' --brightness 40
hefesto-dualsense4unix test rumble --weak 128 --strong 64
```

Os três pedem ao serviço primeiro e só vão direto ao controle com ele parado
(socket ausente ou conexão recusada). Se o serviço recusa, o comando diz o motivo
e sai com 2; se não responde a tempo, diz isso e sai com 1. O mesmo vale para
`profile activate`, `status` e `battery`. Modo ou parâmetros que não servem ao
`test trigger` saem com 2 e a lista do que serve.
`test trigger --raw` escreve o efeito cru e recusa com o serviço rodando: o
serviço sobrescreveria o efeito em menos de meio segundo. Para usá-lo, pare o
serviço (`systemctl --user stop hefesto-dualsense4unix`), rode e religue.

`lightbar-reset` manda o pedido de «Reset LED state» ao controle. O envio
automático dele saiu do produto no commit `108b711`, porque ele travava a barra
de luz até o controle ser desligado; o comando fica para medir. Ele apaga também
as luzes de jogador. `player-leds` liga e desliga a escrita das luzes de
jogador, para isolar quem trava a barra.

O protocolo está em [ipc-unix-socket.md](../protocol/ipc-unix-socket.md) e na
[referência do DualSense](../protocol/dualsense-referencia-canonica.md).
