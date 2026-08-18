<div align="center">

<img src="assets/appimage/Hefesto-Dualsense4Unix.png" width="120" alt="Logo do Hefesto — DualSense4Unix">

# Hefesto — DualSense4Unix

**Gerenciador DualSense para Linux**

[![Licença](https://img.shields.io/badge/licen%C3%A7a-MIT%20%2B%20GPL--2.0-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10+-green.svg)](https://www.python.org/)
[![GTK](https://img.shields.io/badge/GTK-3.0-green.svg)](https://www.gtk.org/)
[![Versão](https://img.shields.io/badge/vers%C3%A3o-0.9.4.2%20alfa-6a3fb4.svg)](CHANGELOG.md)
[![Testes](https://img.shields.io/badge/testes-mais%20de%207000-brightgreen.svg)](tests/)
[![CI](https://github.com/[REDACTED]/hefesto-dualsense4unix/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/[REDACTED]/hefesto-dualsense4unix/actions/workflows/ci.yml)

</div>

---

```
Versão: 0.9.4.2 (alfa)
Alvo:   Linux com systemd-logind · Python 3.10+
Licença: MIT, exceto `assets/dkms/*` (GPL-2.0) — ver LICENSE e NOTICE
```

> **Alfa — software em maturação.** O Hefesto funciona e é usado todo dia na
> máquina em que é desenvolvido, mas ele mexe em partes sensíveis do sistema
> (regras udev, módulos de kernel, serviços e a configuração da Steam), e a
> validação em hardware cobre uma máquina só. Nada aqui promete estabilidade que
> ainda não foi medida. Leia [Limitações conhecidas](#limitações-conhecidas)
> antes de instalar.

## O que é

O Hefesto faz o DualSense do PS5 se comportar no Linux como se comporta no
console: **gatilhos adaptativos**, barra de luz, vibração na força que você
escolher, LEDs de jogador, giroscópio e touchpad. Com mais de um controle
plugado, cada um vira um jogador — co-op local sem configurar nada.

Fora do jogo, o mesmo controle vira mouse e teclado, para navegar do sofá.

Por baixo é um daemon em Python com três frentes de comando: uma janela GTK3, uma
interface de terminal e uma linha de comando. Controles de outras marcas
(Nintendo Pro, 8BitDo em modo Switch no cabo ou em modo DirectInput/PS4 por
Bluetooth) entram como jogadores adicionais.

> **NOTA DATADA — 06/08/2026: "cada um vira um jogador" vale para os DualSense;
> para os controles de outras marcas, NÃO.** As duas frases acima ficam onde
> estão porque decisão medida não se apaga — esta nota diz o que caducou nelas.
>
> **GRAU: MEDIDO**, na máquina dela em 06/08/2026 às 22h40, com um DualSense, um
> Nintendo Pro e um 8BitDo ligados ao mesmo tempo: `coop status` respondeu
> **"jogadores ativos: 1"** e `controller list` mostrou **um** controle. Controle
> de outra marca **não entra na contagem de jogadores e não ganha controle
> virtual próprio** — ele recebe **número e luz**, e chega ao jogo como o gamepad
> nativo que já era.
>
> **GRAU: SEM PROVA** — que o jogo veja os três como jogador 1. É o relato dela
> (*"os 3 controles conectados e com os 3 como player 1"*); o caminho até o jogo
> não foi instrumentado nessa medição.
>
> **O que é verdade hoje:** cada **DualSense** vira um jogador, com controle
> virtual próprio; controle de outra marca entra na **lista de externos**, com
> número e luz próprios. A cura tem dona e ordem — as entregas E3 e E4 da
> [LUGAR-À-MESA-01](docs/process/sprints/2026-08-06-LUGAR-A-MESA-01-tres-controles-ligados-e-um-jogador-so.md),
> que ela autorizou em 07/08/2026 **só depois da MÁSCARA-01**.

### O que ele entrega

- **Gatilhos adaptativos** — 19 modos numa grade (Rígido, Pulso, Galope,
  Metralhadora, Arco de flecha, Arma automática e os demais), ajustáveis por
  gatilho e salvos no perfil. Os nomes em inglês (`Rigid`, `Galloping`, …)
  continuam sendo os do perfil em disco e os do protocolo.
- **Um controle virtual por jogador** — o jogo vê um DualSense completo (com
  vibração, gatilhos, luz e giroscópio) ou um Xbox 360, conforme a máscara que
  você escolher. Ver [os três modos](docs/usage/modos.md).
- **Perfis por jogo** — trocam sozinhos quando você abre a janela do jogo, com um
  cadeado para quando você não quiser que troquem.
- **Luzes** — cor da lightbar por controle (com cores automáticas de jogador) e
  o **desenho das 5 luzes** de jogador, com os presets do P1 ao P4, todas acesas
  e todas apagadas, no padrão oficial do PS5. O desenho é aparência: o número do
  controle continua sendo o do cabeçalho.
- **Vibração com política** — Economia (30%), Balanceado (100%), Máximo (150%)
  ou Auto por bateria, aplicada ao que o jogo pede antes de chegar ao motor. Um
  controle deslizante vai de 0 a 200 para quem quiser sair dos quatro degraus.
- **Protocolo do protocolo UDP dos mods, parcialmente** — servidor UDP em `127.0.0.1:6969` que
  aceita o envelope do aplicativo de terceiro e as seis instruções principais
  (`TriggerUpdate`, `TriggerThreshold`, `RGBUpdate`, `PlayerLED`, `MicLED`,
  `ResetToUserSettings`). **Os 12 modos de gatilho "prontos" do protocolo UDP dos mods**
  (`Hard`, `Soft`, `Choppy`…) **ainda não têm tradução** — são curvas de força
  fechadas, e as tabelas que circulam estão num repositório sem licença. Um mod
  que use só os modos paramétricos funciona; um que chame `Instruction.Hard()`
  não faz nada. A lista completa do que falta está em
  [docs/protocol/udp-schema.md](docs/protocol/udp-schema.md).
- **O touchpad continua sendo o touchpad do sistema** — em qualquer um dos três
  modos, o dedo no touchpad do DualSense move o cursor pelo libinput, como move
  quando o controle é plugado sem o Hefesto instalado. Decisão dela, de
  09/08/2026: *"a ideia do touchpad é ele voltar a funcionar assim, seja no modo
  nativo ou dualsense"*. Só o touchpad do **controle virtual** fica fora do
  libinput — era ele quem duplicava cada toque dentro do jogo.
- **Teclado na tela pelo controle** — L3 abre, R3 fecha. É o único caminho de
  fábrica para escrever texto, e o `install.sh` instala o programa sozinho
  (`wvkbd` em Wayland, `onboard` em X11).
- **Automação** — socket JSON-RPC local para scripts e um sistema de plugins
  Python com ganchos de tique, botão e bateria.

## Instalação

> **Onde esta versão mora — instale pela tag, não por branch nenhuma.** O ponto
> recomendado é a tag da versão corrente, hoje a **`v0.9.4`**. Duas ressalvas
> antes de clonar:
>
> - **Não clone por branch.** As páginas de uso já mandaram, no passado, clonar
>   `-b sprint/harmonia-uhid` para pegar "a alfa 0.1.1"; aquela branch está
>   parada dois lançamentos atrás. Tag, sempre.
> - **O repositório de origem `AndreBFarias/hefesto-dualsense4unix` não tem este
>   código**: o `main` dele está no commit `398d3ed` e o último lançamento de lá
>   é a **v3.0.0, de 28/04/2026**. Clonar de lá entrega o projeto anterior a tudo
>   isto.
>
> Conferido em 30/07/2026 contra o `pyproject.toml`.
>
> **NOTA DATADA — 10/08/2026: esta caixa dizia `v0.7.0` e o comando abaixo
> mandava `git checkout v0.7.0`.** Caducou em 02/08/2026, quando a 0.9.4 saiu:
> **GRAU: MEDIDO** hoje, `scripts/check_version_consistency.py` responde *"11
> alvo(s) versionado(s) em 0.9.4"* e o `pyproject.toml` traz `version =
> "0.9.4"`. As páginas de uso ([`quickstart.md`](docs/usage/quickstart.md) e
> [`instalacao.md`](docs/usage/instalacao.md)) já diziam `v0.9.4` — era esta
> capa que estava atrás, e quem seguiu o comando daqui instalou **um
> lançamento a menos** por oito dias.

```bash
git clone https://github.com/[REDACTED]/hefesto-dualsense4unix.git
cd hefesto-dualsense4unix
git checkout v0.9.4
./install.sh
```

### O controle precisa estar ligado no cabo?

Não para instalar — o `install.sh` provisiona o sistema (regras udev, módulos,
áudio, Bluetooth) e não fala com o controle. Mas **ligue o DualSense no cabo USB
antes de abrir a janela pela primeira vez**: é assim que o Hefesto elege o
controle principal, cria o gamepad virtual e liga a leitura de gatilhos, LEDs,
toque, giroscópio e microfone. Só o cabo dá as duas coisas de uma vez: energia
para o rádio interno e o caminho HID completo.

O que muda entre cabo e rádio, medido neste projeto:

| | USB (cabo) | Bluetooth |
|---|---|---|
| Envelope do relatório | `0x02`, sem checksum | `0x31`/`0x32` com CRC-32 e número de sequência |
| Cor e luzes de jogador | pelo nó do kernel em `/sys` | idem, e o caminho da biblioteca é inerte por rádio |
| Microfone | canal de captura direto | Opus tunelado dentro do próprio HID |
| Custo de ligar o microfone | nenhum no caminho de input | cerca de **35% dos relatórios de input** — o áudio divide a mesma fila |

Se o controle aparecer conectado e sem reagir, a página
[Solução de problemas](docs/usage/troubleshooting.md) tem o roteiro; por rádio,
comece pela [página de Bluetooth](docs/usage/bluetooth.md).

O instalador mostra um seletor de formato, pede a senha de administrador uma vez
e conduz o resto. As perguntas têm padrão seguro — dá para responder tudo com
Enter. Sem terminal interativo, use `./install.sh --yes`.

Depois, abra pelo menu de aplicativos ("Hefesto — DualSense4Unix") ou:

```bash
hefesto-dualsense4unix-gui
```

**Antes de instalar, saiba o que ele toca.** O Hefesto não é um aplicativo de
espaço de usuário puro: boa parte das curas mora em regra de udev, módulo de
kernel e serviço de sistema. Com os padrões de fábrica ele grava 15 regras udev
(mais uma 16ª que só entra por opt-in), drop-ins de `modprobe` e do BlueZ,
serviços em `/etc/systemd/system`, **três** módulos de kernel via DKMS
(`hid-nintendo`, `hid-playstation` e `rtw88-usb`), um parâmetro no cmdline do
kernel e ajustes na
configuração da Steam — cada um com sua flag de opt-out, e todos revertidos pelo
`./uninstall.sh`. A lista completa, item por item, está em
**[docs/usage/instalacao.md](docs/usage/instalacao.md)**.

Existem também pacotes `.deb`, Flatpak, AppImage, Arch, Fedora e Nix; para a
alfa, o caminho testado é o do código-fonte.

## Como usar

### A janela

Dez abas. A primeira, **Início**, é a de decisão: no quadro *"Quando o jogo
abrir"* escolhe-se *o que o controle faz agora* e como o jogo o enxerga.

| Modo | O que acontece |
|---|---|
| **Controlar o PC** | o controle vira mouse e teclado |
| **Jogar pelo Hefesto** | o jogo enxerga um controle virtual — é o padrão para jogar, e o único modo com co-op local |
| **Conexão Nativa (Sony)** | o Hefesto solta o controle e o jogo fala direto com ele |

A segunda pergunta que a janela responde tem aba própria desde 10/08/2026: a
**No jogo** mostra, recurso por recurso e com a linha sempre na mesma posição,
o que está atravessando para o jogo — giroscópio, vibração, gatilho, luz,
clique do touchpad e som do controle. A **Status** responde pelo controle
**físico**; a **No jogo**, pelo que o jogo recebe. Ela **só aparece com um jogo
da Steam aberto**: entra na tira quando o jogo abre e sai quando ele fecha.

As outras oito abas — Status, Gatilhos, Lightbar, Rumble, Perfis, Sistema,
Emulação e Navegação — estão descritas uma a uma em
**[docs/usage/interface.md](docs/usage/interface.md)**.

### Atalhos no próprio controle

| Gesto | Ação |
|---|---|
| PS + D-pad cima / baixo | perfil seguinte / anterior |
| PS (toque curto) | abre a Steam (configurável) |
| PS + Options | modo jogo: suspende a emulação de mouse e teclado |
| L3 / R3 (clique no analógico) | abre / fecha o **teclado na tela** |
| Botão de microfone | muta o microfone do sistema |

O **teclado na tela do L3 é o único caminho de fábrica para escrever texto**:
nenhum dos nove atalhos de fábrica digita uma letra (são Super, PrintScreen,
Alt+Tab, Alt+Shift+Tab, Enter, Delete e Backspace). Ele depende de um programa
do sistema, e desde 10/08/2026 o `install.sh` o instala sozinho, sem flag —
`wvkbd` em sessão Wayland, `onboard` em X11. Numa instalação anterior a essa
data, ou se você pulou o passo:

```bash
sudo apt install wvkbd     # sessão Wayland (COSMIC, GNOME Wayland, KDE Wayland)
sudo apt install onboard   # sessão X11
```

A escolha não é gosto: o `onboard` digita por XTEST, e em sessão Wayland ele
abre e as teclas só alcançam clientes XWayland — pior do que não abrir. O
`wvkbd` é cliente Wayland puro e digita pelo
`zwp_virtual_keyboard_manager_v1`. Sem nenhum dos dois instalado, o L3 avisa na
tela em vez de não fazer nada.

Detalhes e configuração em [docs/usage/hotkeys.md](docs/usage/hotkeys.md).

### Linha de comando

```bash
hefesto-dualsense4unix status                     # estado do daemon e do controle
hefesto-dualsense4unix doctor                     # diagnóstico ponta a ponta (--fix corrige)
hefesto-dualsense4unix battery                    # bateria
hefesto-dualsense4unix profile list               # perfis salvos
hefesto-dualsense4unix profile activate fps
hefesto-dualsense4unix gamepad on --flavor xbox   # o jogo vê um Xbox 360
hefesto-dualsense4unix mouse on                   # controle vira mouse e teclado
hefesto-dualsense4unix native on                  # solta o controle para o jogo
hefesto-dualsense4unix led --color "#FF0080"      # lightbar
hefesto-dualsense4unix mic bt-status              # pré-condições do mic por Bluetooth
hefesto-dualsense4unix mic bt                     # sobe a ponte do mic por Bluetooth
hefesto-dualsense4unix tui                        # interface de terminal
```

O daemon roda como serviço `--user`:

```bash
systemctl --user enable --now hefesto-dualsense4unix.service
journalctl --user -u hefesto-dualsense4unix -f
```

Referência completa dos comandos em [docs/usage/cli.md](docs/usage/cli.md).

## Capturas de tela

As dez abas, na ordem em que aparecem na janela, na resolução em que ela usa a
janela maximizada. São geradas por `scripts/gui-captura/retratar_abas.py` — um
comando, sem clique nenhum — e por isso **acompanham a versão**: quem mexe na
interface roda o script antes de commitar, e estas imagens deixam de poder
envelhecer.

| | |
|---|---|
| **Início** — quando o jogo abrir | **Status** — tudo o que o controle está fazendo |
| [![Início](docs/usage/assets/readme_inicio.png)](docs/usage/interface.md) | [![Status](docs/usage/assets/readme_status.png)](docs/usage/interface.md) |
| **No jogo** — o que atravessa para o jogo | |
| [![No jogo](docs/usage/assets/readme_no_jogo.png)](docs/usage/interface.md) | |
| **Gatilhos** — os dezenove modos de resistência | **Lightbar** — a cor e o desenho das cinco luzes |
| [![Gatilhos](docs/usage/assets/readme_gatilhos.png)](docs/usage/interface.md) | [![Lightbar](docs/usage/assets/readme_lightbar.png)](docs/usage/interface.md) |
| **Rumble** — a intensidade da vibração dos jogos | **Perfis** — um ajuste por jogo, que entra sozinho |
| [![Rumble](docs/usage/assets/readme_rumble.png)](docs/usage/interface.md) | [![Perfis](docs/usage/assets/readme_perfis.png)](docs/usage/interface.md) |
| **Sistema** — o serviço, a saúde e os jogos da Steam | **Emulação** — como o jogo vê o controle |
| [![Sistema](docs/usage/assets/readme_sistema.png)](docs/usage/interface.md) | [![Emulação](docs/usage/assets/readme_emulacao.png)](docs/usage/interface.md) |
| **Navegação** — o controle como mouse e teclado | |
| [![Navegação](docs/usage/assets/readme_navegacao_ds.png)](docs/usage/interface.md) | |

O que cada uma faz, em detalhe, está em
[docs/usage/interface.md](docs/usage/interface.md).

**Por que estas fotos não têm dado real.** Elas nascem da própria interface
montada do zero, alimentada pelos dublês da suíte de testes — o script **nunca
fala com o daemon**. Isso não é cuidado de quem gerou: é regra travada por
teste (`test_retrato_das_abas_nao_vaza_dado_real.py`), porque uma foto antiga
desta seção precisou ser borrada à mão para esconder o endereço Bluetooth dos
controles, e **os portões de anonimato deste projeto não varrem imagens**.

## Limitações conhecidas

**Pareamentos Bluetooth somem — por dois motivos diferentes.** Se você procurar
só um, vai procurar no lugar errado metade das vezes:

- **Com crash do `bluetoothd`.** Corrupção de heap no serviço de Bluetooth do
  sistema (`malloc_consolidate(): unaligned fastbin chunk detected`) faz o
  serviço reiniciar e **apagar pareamentos**. O gatilho medido aqui é a
  reconexão de dois controles Nintendo-class em poucos segundos — o Pro
  Controller genuíno e um 8BitDo em modo Switch se apresentam com o mesmo
  identificador. É um problema aberto do BlueZ, sem correção upstream conhecida,
  e **não temos como consertá-lo daqui**.
- **Sem crash nenhum** (`NRestarts=0` — o serviço nunca reiniciou). A assinatura
  é `src/device.c:search_cb() ...: error updating services: Host is down (112)`,
  e o gatilho é banal: **o controle está pareado por Bluetooth e sendo usado
  pelo cabo ao mesmo tempo**. O rádio dele desliga, o BlueZ insiste em resolver
  os serviços de um endereço que não responde, e termina removendo o device.
  Medido em 25/07/2026.

O que fizemos nos dois casos foi reduzir o estrago: o Hefesto fotografa os
pareamentos na borda de cada conexão nova. Mitigação, e como distinguir um do
outro no log, em [docs/usage/bluetooth.md](docs/usage/bluetooth.md).

**8BitDo por Bluetooth: use o modo DirectInput/PS4, não o modo Switch.** Até
25/07/2026 esta seção dizia que o cabo era a única via confiável — e estava
errada por uma premissa, não por medição. Em modo Switch o controle se anuncia
como `057e:2009`, cai no `hid-nintendo` e morre no probe; em **modo
DirectInput/PS4** ele se anuncia como `054c:05c4`, o `hid-playstation` assume e
ele conecta de primeira. Validado ao vivo com **quatro controles por Bluetooth
simultâneos** (dois DualSense, um Nintendo Pro e o 8BitDo), um por jogador. Por
cabo, o modo Switch continua sendo o provadamente estável. Tabela de modos,
identidades e níveis de prova em
[docs/usage/troubleshooting-8bitdo.md](docs/usage/troubleshooting-8bitdo.md).

> **NOTA DATADA — 06/08/2026: o "um por jogador" desta linha é um lugar na fila,
> não um jogador na partida.** O que foi validado em 25/07 continua valendo: os
> quatro **conectam** por Bluetooth ao mesmo tempo, e cada um ganha o seu lugar
> na fila do Hefesto. O que caducou é a leitura de que isso são quatro jogadores.
> **GRAU: MEDIDO** em 06/08/2026 às 22h40, com três ligados: `coop status`
> respondeu **"jogadores ativos: 1"**. Os dois externos entram na fila e recebem
> luz; **na contagem de jogadores, não**. Detalhe na
> [LUGAR-À-MESA-01](docs/process/sprints/2026-08-06-LUGAR-A-MESA-01-tres-controles-ligados-e-um-jogador-so.md).

**A cor da barra de luz por Bluetooth perde para a Steam, quando a Steam já está
aberta.** Ela mantém uma via de escrita para cada DualSense e **repinta a barra
de todos eles a cada conexão nova**; se o controle sobe nessa janela, a barra
costuma nascer apagada e a sua cor não fica — e clicar em "Aplicar no controle"
de novo não resolve, porque a disputa é na **conexão** e não no clique.
**GRAU: MEDIDO** em 12/08/2026, com três controles: com a Steam viva no
momento da conexão, **um em três** aceitou a cor; com ninguém disputando antes
de conectar, **três em três**. No **cabo** o problema não aparece. **A culpa
não é da rota:** na mesma noite, sem escritor concorrente, os dois caminhos de
escrita pintaram os controles do rádio, e a cor ficou de pé **136 s** sem
ninguém reforçar nada. O contorno de hoje é ligar os controles **antes** de
abrir a Steam; a cura **entrou no produto**, e o que falta é vê-la vencer a
disputa no aparelho. Detalhe, contornos e a medição no fio em
[docs/usage/troubleshooting.md](docs/usage/troubleshooting.md#20-a-barra-de-luz-não-pega-a-cor-por-bluetooth).

**A validação em hardware é de uma máquina só.** Pop!\_OS 24.04 com COSMIC é o
ambiente onde tudo é medido. Ubuntu tem cobertura de integração contínua, sem
hardware. Fedora, Arch, Debian e Mint têm pacotes mantidos, mas **nenhum foi
rodado com controle real** nesta linha. A versão exata de cada peça dessa
bancada — kernel, Python, BlueZ, GTK —, a faixa que o produto confere sozinho e
o que **não** foi testado estão em
[as versões em que isto funciona](docs/usage/versoes-validadas.md).

**A troca automática de perfil não vê janelas Wayland nativas.** No COSMIC, o
portal ainda não expõe a janela ativa, então o reconhecimento cobre o que roda
sob XWayland — Steam e Proton, entre eles. Para os demais, troque de perfil pela
janela, pela linha de comando ou pelo combo no controle.

**O microfone por Bluetooth funciona, mas entrega metade do sinal.** O DualSense
não fala A2DP/HFP — ele manda o áudio como Opus dentro dos próprios relatórios
HID, e o Hefesto tem a ponte que decodifica isso e publica o microfone no
PipeWire (`hefesto-dualsense4unix mic bt`). Foi medida ao vivo, gravando áudio
de verdade. Duas ressalvas honestas: a ponte é **opt-in** (nunca sobe sozinha —
ligá-la custa ~35% dos relatórios de input, o que reduz as janelas de
giroscópio), e o firmware marca o microfone como mudo em 55% a 75% do tempo com
o mic no ar — sobra por volta de 40% do sinal, e a causa segue **em aberto**
(três hipóteses já foram testadas e refutadas por medição). O **fone** por
Bluetooth continua fora de escopo. Por USB, mic e fone funcionam normalmente.
Detalhe em [docs/usage/bluetooth.md](docs/usage/bluetooth.md).

**Distros sem `systemd-logind`** (Alpine OpenRC, Void runit, Artix) estão fora de
escopo — ver [ADR-009](docs/adr/009-systemd-logind-scope.md).

**Métricas e plugins são opt-in — e as métricas não têm chave para o usuário.**
Os plugins ligam por variável de ambiente
(`HEFESTO_DUALSENSE4UNIX_PLUGINS_ENABLED=1`). Já o endpoint Prometheus depende
de `metrics_enabled` no `DaemonConfig`, e **não existe hoje** variável de
ambiente, flag de linha de comando nem arquivo de configuração que ligue esse
campo: o daemon o constrói com quatro parâmetros só (`poll_hz`,
`auto_reconnect`, `ps_long_press_ms`, `keyboard_emulation_enabled`). Na
prática, subir as métricas exige mexer no código. Ver
[docs/usage/metrics.md](docs/usage/metrics.md).

## Documentação

- **Primeiros passos:** [docs/usage/quickstart.md](docs/usage/quickstart.md)
- **Instalação em detalhe:** [docs/usage/instalacao.md](docs/usage/instalacao.md)
- **As versões em que isto funciona:**
  [docs/usage/versoes-validadas.md](docs/usage/versoes-validadas.md)
- **A janela, aba por aba:** [docs/usage/interface.md](docs/usage/interface.md)
- **Os três modos e a máscara:** [docs/usage/modos.md](docs/usage/modos.md)
- **Perfis:** [docs/usage/creating-profiles.md](docs/usage/creating-profiles.md)
- **Atalhos no controle:** [docs/usage/hotkeys.md](docs/usage/hotkeys.md)
- **Bluetooth:** [docs/usage/bluetooth.md](docs/usage/bluetooth.md)
- **Linha de comando:** [docs/usage/cli.md](docs/usage/cli.md)
- **COSMIC / Wayland:** [docs/usage/cosmic.md](docs/usage/cosmic.md)
- **Quando dá errado:** [docs/usage/troubleshooting.md](docs/usage/troubleshooting.md)
  · [8BitDo](docs/usage/troubleshooting-8bitdo.md)
- **Decisões arquiteturais:** [docs/adr/](docs/adr/)
- **O que o DualSense entende (a referência canônica):**
  [docs/protocol/dualsense-referencia-canonica.md](docs/protocol/dualsense-referencia-canonica.md)
  — o mapa dos 47 bytes do report de saída, os modos de gatilho contra a enum
  oficial da Sony, a rota do áudio, os sensores e o que um gamepad virtual
  precisa cumprir. Cada linha traz o grau de confiança da fonte.
- **Protocolos (UDP, JSON-RPC, gatilhos):** [docs/protocol/](docs/protocol/)
- **Pesquisas e medições:** [docs/research/](docs/research/)
- **Histórico de versões:** [CHANGELOG.md](CHANGELOG.md)

O histórico de desenvolvimento — sprints, estudos, diário de descobertas — saiu
da árvore na faxina (commit `26456fa`) e está preservado inteiro na tag
`arquivo/processo-pre-1.0`. Os 20 comentários de código que ainda citam caminhos
`docs/process/...` se resolvem por ali:

```bash
git show arquivo/processo-pre-1.0:docs/process/ROADMAP.md   # ler um arquivo
git checkout arquivo/processo-pre-1.0 -- docs/process       # trazer a árvore
```

**Essa tag só existe no fork.** Ela não foi publicada em
`AndreBFarias/hefesto-dualsense4unix` (conferido: zero ocorrências em
`git ls-remote --tags`). Quem clonou pelo comando da seção
[Instalação](#instalação) já a tem; quem clonou do repositório de origem
precisa buscá-la antes:

```bash
git remote add fork https://github.com/[REDACTED]/hefesto-dualsense4unix.git
git fetch fork --tags
```

**Sobre os dois checklists de validação em hardware que moram nesse arquivo.**
`CHECKLIST_HARDWARE_V2.md` (57 itens) e `CHECKLIST-VALIDACAO-5-ONDAS.md` (43
itens) declaram um ritual pré-release: preencher os checkboxes em controle real
e arquivar o documento preenchido em `docs/process/validacoes/<release>/`. Esse
ritual **nunca foi executado**: os dois estão com **zero** caixas marcadas, e o
diretório `docs/process/validacoes/` não existe em nenhum commit da história do
repositório. Eles ficam preservados como registro de intenção — são um bom
roteiro de teste manual —, mas **não são o processo em vigor**. O processo em
vigor é o descrito acima: integração contínua em Ubuntu sem hardware, e
validação em controle real numa máquina só, sem documento assinado.

## Contribuindo

Leia [`.github/CONTRIBUTING.md`](.github/CONTRIBUTING.md) antes de abrir PR. O
essencial: tudo em português do Brasil e com acentuação correta; `pytest`,
`ruff` e `mypy --strict` fechando; e o gate de anonimato passando
(`scripts/check_anonymity.sh`).

```bash
pip install pre-commit && pre-commit install
```

Os ganchos barram na sua máquina o que o CI barraria depois: acentuação faltando,
`ruff` reprovado, gate de anonimato violado.

Relato de uso em distro fora da lista é especialmente bem-vindo: rode
`hefesto-dualsense4unix doctor`, anexe a saída e abra issue com a label
`validation-report`.

## Licença

**MIT, exceto `assets/dkms/*`** — o texto MIT está em [`LICENSE`](LICENSE) e a
exceção, com a auditoria arquivo por arquivo, no [`NOTICE`](NOTICE).

Os três módulos de kernel vendorados em `assets/dkms/` são derivados do Linux e
mantêm a licença própria declarada no cabeçalho SPDX de cada arquivo:
`hid-nintendo` e `hid-playstation` são **GPL-2.0-or-later**; o `rtw88-usb` é
**GPL-2.0 OR BSD-3-Clause** (licença dupla — quem redistribui escolhe um dos
termos). Eles não são linkados ao código Python: são distribuídos como fonte
separada e compilados no destino pelo DKMS.

O [`NOTICE`](NOTICE) declara a proveniência inteira — origem, commit de base,
o que foi modificado em cada módulo, as licenças de todas as dependências
Python e o que o projeto avaliou e **recusou** incorporar.

---

*"A forja não revela o ferreiro. Só a espada."*
