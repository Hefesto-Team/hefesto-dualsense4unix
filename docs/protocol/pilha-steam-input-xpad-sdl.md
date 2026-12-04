# A pilha Steam Input × xpad × SDL — a camada entre o controle e o jogo

**A fonte única de verdade deste projeto sobre o que acontece com um controle
DEPOIS que ele sai do driver e ANTES de o jogo lê-lo.**

- **Levantado em:** 11/08/2026, contra o código das quatro camadas e contra os
  binários instalados **na máquina do usuário**.
- **Por que este arquivo existe:** as três referências que este projeto já tinha
  descrevem o **aparelho** (o DualSense, o Pro, o 8BitDo). Nenhuma descreve os
  três programas que disputam esse aparelho — o `xpad` do kernel, o Steam Input
  e o SDL —, e é justamente aí que moram as regressões que voltam: o controle
  dobrado, o terceiro controle fantasma, a vibração que não chega, a taxa de
  giroscópio que ninguém confere.
- **Leitura pura — nas seções 0 a 6.** Ali nada foi escrito, nenhum serviço
  reiniciado, nenhum controle derrubado: as medições são `strings(1)`, `grep` e
  leitura de arquivo, com a Steam **fechada**.
  **A seção 6-bis é de outra natureza, e foi acrescentada em 12/08/2026:** a seção é
  ensaio no aparelho, com a Steam **aberta**, escrita no `hidraw`, `btmon` no ar e o olho
  de quem confere como aceite. Cada linha de lá tem ensaio em `docs/data/ensaios.csv`.
  **A seção 5-bis, de 13/09/2026, é sonda só-leitura** com o vpad vivo: nenhuma
  biblioteca abriu `hidraw`, e nenhum contêiner da Steam foi iniciado.
  **A seção 5-ter, de 17/09/2026, é leitura passiva com o JOGO FECHADO:** nós
  evdev e `hidraw` do vpad abertos só para ler, sem `EVIOCGRAB`; o binário do
  jogo varrido no disco; nada escrito em perfil, em `.vdf` ou em `launch_env`.
- **Documentos irmãos:** a
  [referência canônica do DualSense](dualsense-referencia-canonica.md) (o
  aparelho da Sony), a
  [canônica dos externos](externos-referencia-canonica.md) (Pro e 8BitDo) e a
  [paridade Bluetooth × cabo](paridade-bluetooth-versus-cabo.md) (o transporte).
  Quando esta página e uma das três discordarem, **cada uma vence no seu escopo**:
  as outras falam do que o controle entende, esta fala do que a pilha do PC faz
  com ele.
- **Regra de uso:** esta página vence sobre docstring e comentário — mas só nas
  linhas marcadas ALTA ou MEDIDO AQUI.

---

## 0. Como ler esta página

### 0.1 Os graus

Os mesmos das outras canônicas, pelo mesmo motivo: este projeto já tomou decisão
errada por confundir "documentação de comunidade" com "fato".

| grau | significa |
|---|---|
| **ALTA** | está no código-fonte citado com `arquivo:linha`, lido nesta sessão |
| **MÉDIA** | documentação de projeto respeitado, ou binário desta máquina que confirma o mecanismo sem mostrar a lógica |
| **BAIXA** | inferência, ou fonte única |
| **MEDIDO AQUI** | conferido nesta máquina, em 11/08/2026, com o comando citado |
| **NÃO MEDIDO** | escrito para ser medido depois; nenhum número existe |

### 0.2 O critério — contra QUE versão cada linha foi lida

Esta seção não é formalidade. A armadilha nº 1 do Hefesto é *medir contra a
biblioteca errada*: em 01/08 o gamepad virtual foi medido contra a `libSDL2` do
sistema e concluiu-se que ele não entregava nada — a biblioteca que os jogos
usam entrega tudo. Aconteceu de novo em 10/09, com o giroscópio do vpad (seção
5-bis).

| camada | de onde vem o código citado | o que roda na máquina do usuário |
|---|---|---|
| `xpad` | `torvalds/linux`, **tag `v7.0`**, `drivers/input/joystick/xpad.c` (2346 linhas) | **MEDIDO AQUI:** kernel `7.0.11-76070011-generic`, `CONFIG_JOYSTICK_XPAD=m`, `CONFIG_JOYSTICK_XPAD_FF=y`, `CONFIG_JOYSTICK_XPAD_LEDS=y` |
| `hid-playstation` | `torvalds/linux`, tag `v7.0` | DKMS do Hefesto, ver a canônica dos externos §1.1 |
| SDL3 | `libsdl-org/SDL`, branch `main`, buscado em 11/08/2026 | **MEDIDO AQUI:** a que a Steam distribui é `SDL-release-3.4.0-1163-g2d7f30078` (`steamrt64/libSDL3.so.0`, de 21/07) |
| SDL2 | `libsdl-org/SDL`, branch `SDL2` | **MEDIDO AQUI:** `libSDL2-2.0.so.0.3200.10` nos `pinned_libs` do runtime |
| `winebus.sys` | `ValveSoftware/wine`, branch `proton_10.0` | **MEDIDO AQUI:** Proton 10.0 e 11.0 instalados, mais GE-Proton 10-34, 11-1 e 11-3 |
| Steam Input | `strings(1)` no `steamclient.so` | **MEDIDO AQUI:** `ubuntu12_32/steamclient.so` da instalação do usuário |

ATENÇÃO: **os números de linha do `xpad` mudam entre versões.** O `master` do
kernel estava em `7.2.0-rc7` no dia deste levantamento e tem numeração
diferente da `v7.0` citada aqui. Quem for reconferir tem de declarar a tag,
como esta página declara.

---

## 1. O driver `xpad` — o Xbox 360 no Linux

### 1.1 O que ele é, e o que ele NÃO é

O `xpad` é um driver **USB puro**, não um driver HID. Ele não passa pelo
subsistema `hid`; casa direto na interface USB de classe proprietária da
Microsoft e monta um `input_dev` à mão. Consequência prática que importa aqui:
**um controle sob `xpad` não tem `hidraw`.** Não há canal cru para o espaço de
usuário; tudo que existe é evdev.

Isto é metade da explicação da máscara Xbox 360 deste projeto (a outra metade
está em 1.6): quem fala Xbox 360 fala **só evdev**, e por isso o vpad de
`integrations/uinput_gamepad.py` — que é evdev e nada mais — funciona
perfeitamente naquela máscara e não funciona na máscara DualSense.

**GRAU: ALTA** (`xpad.c` é `drivers/input/joystick/`, usa `usb_driver`,
`usb_fill_int_urb` e `input_allocate_device`; não há uma linha de `hid_*`).

### 1.2 Os endpoints

O probe pega os **dois primeiros endpoints de interrupção** da altsetting — um
IN, um OUT — e recusa o aparelho se faltar qualquer um dos dois:

```c
    for (i = 0; i < 2; i++) {
        struct usb_endpoint_descriptor *ep = &intf->cur_altsetting->endpoint[i].desc;
        if (usb_endpoint_xfer_int(ep)) {
            if (usb_endpoint_dir_in(ep))  ep_irq_in  = ep;
            else                          ep_irq_out = ep;
        }
    }
    if (!ep_irq_in || !ep_irq_out) { error = -ENODEV; goto err_free_in_urb; }
```

`xpad.c:2149-2164` (tag `v7.0`). A URB de entrada é preenchida logo abaixo, em
`:2170-2173`, com **`XPAD_PKT_LEN` = 64 bytes de buffer** (`xpad.c:74`) e o
`bInterval` **do próprio descritor do aparelho** — o driver não impõe taxa
nenhuma. A URB de saída nasce em `xpad_init_output`, `xpad.c:1441-1444`, com o
mesmo buffer de 64 e o `bInterval` do endpoint OUT.

**GRAU: ALTA** — código lido.

> **O buffer de 64 não é o tamanho do pacote.** É o teto alocado; o Xbox 360
> preenche 20 bytes dele. Confundir os dois números é fácil e produz
> engenharia reversa errada.

### 1.3 O pacote de entrada de 20 bytes

O layout vem do **free60**, e é o próprio driver que diz isso — o comentário
acima de `xpad360_process_packet` cita a URL da wiki como procedência
(`xpad.c:886-894`).

| byte | conteúdo | quem lê no driver |
|---|---|---|
| 0 | tipo da mensagem; tem de ser `0x00` | `xpad.c:899-901` (`if (data[0] != 0x00) return;`) |
| 1 | tamanho, `0x14` = 20 | **ninguém** no caminho com fio |
| 2 | direcional (bits 0-3), Start (4), Back (5), L3 (6), R3 (7) | `xpad.c:904-932` |
| 3 | LB (0), RB (1), Guide (2), A (4), B (5), X (6), Y (7) | `xpad.c:934-941` |
| 4 | gatilho esquerdo, 0-255 | `xpad.c:957-964` |
| 5 | gatilho direito, 0-255 | `xpad.c:957-964` |
| 6-7 | analógico esquerdo X, `s16` little-endian | `xpad.c:945-946` |
| 8-9 | analógico esquerdo Y, `s16` **invertido** (`~`) | `xpad.c:947-948` |
| 10-11 | analógico direito X, `s16` | `xpad.c:951-952` |
| 12-13 | analógico direito Y, `s16` **invertido** | `xpad.c:953-954` |
| 14-19 | **não lidos por este driver** | — |

**GRAU do que o driver lê: ALTA** (código). **GRAU do "são 20 bytes e o byte 1
é `0x14`": MÉDIA** — é documentação de comunidade (free60), citada pelo próprio
kernel, e o caminho com fio **nunca confere** esse byte. Só o caminho sem fio
(`xpad360w_process_packet`, `xpad.c:1025-1049`) olha o cabeçalho: exige
`data[1] == 0x1` para considerar os dados válidos e então chama o mesmo parser
deslocado de quatro bytes (`&data[4]`).

**O que sobra é o ponto desta seção:** treze bytes descrevem o controle inteiro.
Não há campo de sensor, não há campo de toque, não há campo de bateria. Volte a
isto em 1.5.

### 1.4 O pacote de rumble

Oito bytes, escritos pelo `input_ff_create_memless`:

```c
    case XTYPE_XBOX360:
        packet->data[0] = 0x00;
        packet->data[1] = 0x08;
        packet->data[2] = 0x00;
        packet->data[3] = strong / 256;  /* left actuator? */
        packet->data[4] = weak / 256;    /* right actuator? */
        packet->data[5] = 0x00;
        packet->data[6] = 0x00;
        packet->data[7] = 0x00;
        packet->len = 8;
```

`xpad.c:1582-1592`. As interrogações nos comentários são **do kernel**, não
desta página.

Registro do efeito: `xpad_init_ff` declara `EV_FF`/`FF_RUMBLE` e usa
`input_ff_create_memless` (`xpad.c:1640-1648`). *Memless* significa que o
kernel não guarda efeito nenhum no aparelho: cada `EVIOCSFF`/`write` do jogo é
convertido em um pacote e enviado. O contraste com o DualSense é total — ver 6.2.

Escalas: `strong`/`weak` são `u16` do evdev e viram um byte cada (`/256`). O
Xbox One divide por 512 (`xpad.c:1621-1622`), o Xbox original tem layout
próprio. **GRAU: ALTA.**

### 1.5 POR QUE o layout Xbox 360 não tem giroscópio nem touchpad

Esta é a seção que o usuário pediu por escrito, e a resposta tem **três camadas
independentes**. Não é uma limitação do Linux, nem uma escolha do driver — é o
protocolo.

**(a) O protocolo não carrega o dado.** O pacote de 1.3 tem vinte bytes, dos
quais treze são consumidos e seis nunca foram documentados como nada. Não há
lugar para três eixos de giroscópio (6 bytes), três de acelerômetro (6 bytes) e
dois pontos de toque (8 bytes) — o pacote inteiro teria de crescer, e ele é
fixo desde 2005. **GRAU: ALTA para "o driver não lê"; MÉDIA para "o hardware
não manda"** (o controle de Xbox 360 fisicamente não tem IMU nem touchpad; isso
é fato de produto, não leitura de código).

**(b) O driver não declara a capacidade.** `xpad_init_input` (`xpad.c:1958`)
percorre exatamente cinco tabelas, e todas cabem numa tela:

| tabela | conteúdo | linha |
|---|---|---|
| `xpad_common_btn` | A, B, X, Y, Start, Select, L3, R3 | `xpad.c:439-443` |
| `xpad360_btn` | LB, RB, Guide (`BTN_MODE`) | `xpad.c:464-468` |
| `xpad_abs` | `ABS_X`, `ABS_Y`, `ABS_RX`, `ABS_RY` — **os dois analógicos** | `xpad.c:470-474` |
| `xpad_abs_pad` | `ABS_HAT0X`, `ABS_HAT0Y` — o direcional | `xpad.c:477-480` |
| `xpad_abs_triggers` | `ABS_Z`, `ABS_RZ` — os gatilhos | `xpad.c:483-486` |

Mais `xpad_btn_paddles` (`xpad.c:489-493`) para os aparelhos com `MAP_PADDLES`,
e `ABS_PROFILE` para o Xbox Adaptive Controller.

**Não existe uma única chamada a `input_set_capability` de `EV_ABS` fora dessa
lista.** Nenhum `ABS_MT_*` (o touchpad multitoque do evdev), nenhum
`INPUT_PROP_POINTER`, nenhum device secundário de sensores. A escala dos eixos
está em `xpad_set_up_abs` (`xpad.c:1918-1947`): analógicos `-32768..32767` com
fuzz 16 e flat 128; gatilhos `0..255` (`0..1023` no Xbox One); direcional
`-1..1`. **GRAU: ALTA.**

**(c) O contraste que fecha o argumento.** O `hid-playstation` registra, para um
único DualSense, **quatro nós de entrada**: o gamepad, o `Motion Sensors`, o
`Touchpad` e o `Headset Jack`. O `xpad` registra **um**
(`input_register_device(xpad->dev)`, `xpad.c:2053`) mais, opcionalmente, um
`led_classdev` para o anel de quatro quadrantes (`xpad_led_probe`,
`xpad.c:1743`). Um aparelho, um nó, sete eixos.

**A consequência para este projeto, e é a consequência que custa:** a máscara Xbox 360
(`045e:028e`, `integrations/uinput_gamepad.py:73-74` (`XBOX360_PRODUCT`)) **não tem onde pôr**
giroscópio, touchpad, lightbar RGB, gatilhos adaptativos ou bateria. Não é bug
nosso nem falta de trabalho: é o formato do aparelho que estamos imitando.
Quem escolhe a máscara Xbox escolhe **rumble por evdev que funciona em tudo** e
paga com as cinco features. Quem escolhe a máscara DualSense recupera as cinco
e passa a depender do `hidraw` — que é onde a seção 3 começa.

Essa troca já estava medida na matriz de paridade e nas notas de
`integrations/uhid_gamepad.py:1-12`; o que faltava era **a explicação escrita**,
e a explicação é esta.

### 1.6 O nome que o `xpad` empresta ao mundo

Uma linha da tabela de aparelhos importa fora do driver:

```c
    { 0x045e, 0x028e, "Microsoft X-Box 360 pad", 0, XTYPE_XBOX360 },
```

`xpad.c:157`. Guarde a string. A string reaparece na seção 2 **sem o driver**.

---

## 2. O espelho do Steam Input

### 2.1 O fato, já medido neste projeto

Registrado na investigação dos três controles,
**MEDIDO** no `/dev/input` da máquina de teste com o jogo aberto, um controle físico na mão e
quatro aparelhos na lista:

| nó | nome | VID:PID | quem é |
|---|---|---|---|
| `event2` | Sony ... DualSense Wireless Controller | `054c:0ce6` | o físico |
| `event6` | DualSense Wireless Controller (Hefesto P1) | `054c:0df2` | o vpad deste projeto |
| `event21` | Microsoft X-Box 360 pad 0 | `28de:11ff` | Steam Input |
| `event23` | Microsoft X-Box 360 pad 1 | `28de:11ff` | Steam Input |

**O Steam Input faz um espelho Xbox de CADA controle que enxerga — inclusive do
gamepad virtual deste projeto.** Dois controles vistos, dois espelhos criados.

### 2.2 O mecanismo — como o espelho nasce

**MEDIDO AQUI, 11/08/2026**, por `strings(1)` no
`~/.steam/debian-installation/ubuntu12_32/steamclient.so`:

```
Couldn't initialize virtual gamepad: Couldn't open /dev/uinput for writing
Couldn't initialize virtual gamepad: Couldn't write device description
Couldn't initialize virtual gamepad: Couldn't configure axes
Couldn't initialize virtual gamepad: Couldn't configure buttons
Couldn't initialize virtual gamepad: Couldn't configure haptics
Microsoft X-Box 360 pad %u
/dev/uinput
%s/%s/virtualgamepadinfo.txt
SDL_GAMECONTROLLER_ALLOW_STEAM_VIRTUAL_GAMEPAD
SteamVirtualGamepadInfo
SteamVirtualGamepadInfo_Proton
```

Isto fecha o mecanismo inteiro, e cada linha responde a uma pergunta:

1. **Como o Steam cria o espelho:** abrindo `/dev/uinput` e escrevendo uma
   descrição de device — o **mesmo** mecanismo que este projeto usa no vpad de
   `integrations/uinput_gamepad.py`. Não é HID, não é kernel driver, não é
   `xpad`: é um evdev sintético. Foi por isso que aquela investigação encontrou
   o processo `steam` como o único com `/dev/uinput` aberto além do
   `input-remapper` do sistema.
2. **Com que nome:** `Microsoft X-Box 360 pad %u` — a string da seção 1.6, com
   um índice colado. O Steam **imita o nome do driver `xpad`** para que
   qualquer jogo que reconheça "um Xbox 360" reconheça o espelho, mas o
   aparelho não passa pelo `xpad` em ponto nenhum.
3. **Com que VID/PID:** `28de:11ff` — Valve, não Microsoft. O par está nomeado
   no SDL como `USB_VENDOR_VALVE` (`usb_ids.h:68`) e
   `USB_PRODUCT_STEAM_VIRTUAL_GAMEPAD` (`usb_ids.h:208`), e classificado como
   `k_eControllerType_UnknownNonSteamController` em `controller_list.h:665`.
   **A dissociação nome × identidade é o ponto:** quem procurar por nome acha um
   Xbox 360; quem procurar por VID/PID acha a Valve. Ferramentas que casam por
   nome (inclusive as nossas) veem uma coisa; o SDL vê outra.
4. **Como o jogo distingue um espelho do outro:** pelo arquivo
   `virtualgamepadinfo.txt`, cujo caminho o Steam exporta na variável
   `SteamVirtualGamepadInfo` (e `SteamVirtualGamepadInfo_Proton` para o lado
   Windows).

**GRAU dos quatro pontos: MEDIDO AQUI** para a existência das strings no
binário da máquina de teste; **ALTA** para o significado de cada uma, que vem do código do SDL
citado abaixo.

### 2.3 Como o SDL lê o espelho

Três funções, todas em `libsdl-org/SDL` branch `main`:

- **Reconhecimento por VID/PID**, `SDL_joystick.c:3334-3341`:

  ```c
  bool SDL_IsJoystickSteamVirtualGamepad(Uint16 vendor_id, Uint16 product_id, Uint16 version)
  {
  #ifdef SDL_PLATFORM_MACOS
      return (vendor_id == USB_VENDOR_MICROSOFT && product_id == USB_PRODUCT_XBOX360_WIRED_CONTROLLER && version == 0);
  #else
      return (vendor_id == USB_VENDOR_VALVE && product_id == USB_PRODUCT_STEAM_VIRTUAL_GAMEPAD);
  #endif
  }
  ```

  ATENÇÃO: **no macOS o critério é `045e:028e` com `version == 0`** — que é
  exatamente o par da máscara Xbox 360 deste projeto
  (`integrations/uinput_gamepad.py:73-74` (`XBOX360_PRODUCT`)). No Linux isso **não** acontece, e
  esta página só se responsabiliza pelo Linux; mas quem um dia portar o projeto
  precisa saber que a colisão existe. **GRAU: ALTA.**

- **Descoberta e ordenação**, `SDL_sysjoystick.c:867-915`: o SDL varre
  `/dev/input`, filtra por `USB_VENDOR_VALVE`/`USB_PRODUCT_STEAM_VIRTUAL_GAMEPAD`
  e extrai o **slot** do nome, procurando a substring `"pad "` seguida de
  dígito (`GetSteamVirtualGamepadSlot`, `SDL_sysjoystick.c:237-252`). É por isso
  que o `%u` do `steamclient.so` importa: o número no nome **é** a ordem dos
  jogadores. Os espelhos são então ordenados por slot antes de qualquer outro
  joystick. **GRAU: ALTA.**

- **Nome e identidade que o jogo vê**, `SDL_steam_virtual_gamepad.c:141-150`: o
  SDL só liga esse caminho se a variável `SteamVirtualGamepadInfo` existir no
  ambiente do jogo, e o desliga de propósito quando o executável é
  `wine64-preloader` (*"Wine launched by Steam, ignoring SteamVirtualGamepadInfo"*
  — string presente também no `libSDL3.so.0` da máquina de teste, **MEDIDO AQUI**). **GRAU: ALTA.**

### 2.4 O ramo que decide se o espelho chega ao jogo — e ele vem ANTES da lista de ignorados

Este é o achado mais importante desta página, e ele **qualifica** a cura dos três controles sem derrubá-la.

`SDL_gamepad.c:3273-3331` (SDL3) e `SDL_gamecontroller.c:2119-2177` (SDL2) têm o
**mesmo** corpo, na mesma ordem:

```c
    const char *hint = SDL_getenv_unsafe("SDL_GAMECONTROLLER_ALLOW_STEAM_VIRTUAL_GAMEPAD");
    bool allow_steam_virtual_gamepad = SDL_GetStringBoolean(hint, false);
    ...
    if (SDL_IsJoystickSteamVirtualGamepad(vendor_id, product_id, version)) {
        return !allow_steam_virtual_gamepad;          /* <= retorna AQUI */
    }

    if (SDL_allowed_gamepads.num_included_entries > 0) { ... }
    else {
        if (SDL_VIDPIDInList(vendor_id, product_id, &SDL_ignored_gamepads)) return true;
        return false;
    }
```

Leia a ordem: **para o par `28de:11ff`, a função retorna antes de consultar
`SDL_GAMECONTROLLER_IGNORE_DEVICES`.** Portanto, do ponto de vista do SDL:

- com `SDL_GAMECONTROLLER_ALLOW_STEAM_VIRTUAL_GAMEPAD` **ausente ou 0**, o SDL
  já ignora os espelhos sozinho — e o par `0x28de/0x11ff` que este projeto
  acrescentou ao `_IGNORE_VALUE` (`daemon/launch_env.py:97`, emitido em `:156-158`) é
  **redundante**, não errado;
- com a variável **em 1**, o SDL usa os espelhos — e aquele par **não os
  esconde**, porque a lista de ignorados nunca é consultada para ele.

**GRAU: ALTA** — código lido nas duas gerações do SDL, e a variável está
presente por nome no `steamclient.so` da máquina de teste (**MEDIDO AQUI**).

**O que isto NÃO diz.** Não diz que a cura dos três controles é inútil: um
jogo pode não usar SDL (título nativo com input próprio, Unity antigo, ou um
executável Windows que só enxerga o mundo pelo `winebus`), e nesses caminhos o
par não passa por este ramo.

### 2.4-bis MEDIDO EM JOGO — 11/08/2026

O item que a seção 7 listava como não medido foi medido no mesmo dia, com um
jogo em sessão (`AppId 1599660`, que está na allowlist de exceção) e os
controles na mesa. Instrumento: `scripts/medir_steam_virtual_gamepad.sh`,
leitura pura de `/proc/<pid>/environ`.

**1. A variável está em 1, e no processo do jogo.**
`SDL_GAMECONTROLLER_ALLOW_STEAM_VIRTUAL_GAMEPAD=1` apareceu em cinco processos
da árvore da Steam, incluindo o `reaper SteamLaunch` e o binário do jogo. **A
suspeita estava certa quanto ao mecanismo:** o atalho vence, e o par
`0x28de/0x11ff` do nosso `_IGNORE_VALUE` não esconde espelho nenhum.

**2. E, ainda assim, o defeito NÃO se manifesta — porque não há espelho.**
Varredura de `/sys/class/input` com o jogo rodando: nenhum dispositivo
`X-Box 360 pad` nem `Steam Virtual`. O atalho autoriza um aparelho que a Steam
não criou. O par continua **redundante**, agora por medição e não por leitura.

**3. A metade que importa da nossa lista funciona, e é outra.** O jogo recebeu
`SDL_GAMECONTROLLER_IGNORE_DEVICES=0x054c/0x0ce6,0x28de/0x11ff`. O primeiro par
é o DualSense **físico** — ele **não** passa pelo atalho (não é o gamepad
virtual da Steam), então é consultado pelo caminho normal. É ele que faz o jogo
enxergar os vpads em vez dos físicos. Também chegou
`PROTON_DISABLE_HIDRAW=0x054C/0x0CE6`, escondendo só o físico e deixando o
`0x0DF2` do vpad intacto — que é o desenho.

**4. O quadro de dispositivos no momento da medição**, e ele fecha a história:
dois DualSense físicos (`054c:0ce6`), **dois vpads do Hefesto** (`054c:0df2`,
P1 e P2), dois controles Nintendo, e **zero espelhos**. O co-op de dois
jogadores estava de pé, num jogo com exceção de Steam Input ativa — que é
exatamente o que `docs/usage/jogos-e-mascaras.md` afirmava ser impossível até
ser corrigido no mesmo dia.

**5. O ACEITE DE PRODUTO, no mesmo jogo, e é o que decide.** Na hora da prova,
os 4 controles conectaram certo, cada um com o seu jogador e a sua
vibração. Quatro controles, cada um com o seu número, a sua vibração e o resto —
com a exceção de Steam Input ativa naquele appid.

Isso fecha o par que este documento vinha perseguindo. A leitura do fonte
previa um risco real; a medição de ambiente confirmou o mecanismo e mostrou que
ele não tem alvo; e o olho de quem confere confirmou o resultado. **Os três concordam**, e
é raro — na maior parte desta sessão eles discordaram, e foi por isso que a
sessão existiu.

**GRAU: MEDIDO AQUI.** O que continua sem medição é o comportamento com um
título que **use** o espelho: se um dia a Steam voltar a criá-lo, o atalho
passa a decidir, e aí o par vira o problema que a leitura do fonte previu. O
instrumento fica no repositório justamente para isso — é uma linha de comando,
com a Steam aberta.

### 2.5 O que faz o jogo escolher um dispositivo ou outro

Quatro critérios, em ordem de força:

1. **O que o jogo consegue ver.** Um aparelho escondido por `IGNORE_DEVICES` não
   é escolhido porque não existe para a biblioteca. É o único critério que este
   projeto controla.
2. **A ordem de enumeração.** O SDL põe os espelhos do Steam **por slot, antes
   dos demais** (`SDL_sysjoystick.c:867-915`). Um jogo que atribui jogador 1 ao
   primeiro joystick da lista escolhe o espelho.
3. **O tipo declarado.** O espelho é um Xbox 360 (prompts Xbox, mapeamento
   `xinput`); o vpad em máscara DualSense é um PS5 Edge (prompts PlayStation).
   Jogos que preferem um layout específico usam isto.
4. **O nome.** Jogos que casam por substring — `"Wireless Controller"` para
   DualSense, `"X-Box 360"` para Xbox — decidem por aqui, e é por isso que a
   canônica do DualSense exige aquela substring no item 4 do checklist do §7.

---

## 3. A desduplicação por VID/PID

### 3.1 `SDL_GAMECONTROLLER_IGNORE_DEVICES` — onde funciona de verdade

O hint é lido **uma vez**, na inicialização do subsistema
(`SDL_LoadVIDPIDList(&SDL_ignored_gamepads)`, `SDL_gamepad.c:3030-3031`; em
SDL2, `SDL_gamecontroller.c:1932-1933`), e consultado em **dois** pontos que
importam:

- **na camada de gamepad**, `SDL_ShouldIgnoreGamepad` (o corpo de 2.4) — decide
  se o aparelho vira um `SDL_Gamepad`;
- **na camada HIDAPI**, `SDL_hidapijoystick.c:384-386`:

  ```c
    if (SDL_ShouldIgnoreJoystick(device->vendor_id, device->product_id, device->version, device->name)) {
        return NULL;
    }
  ```

  ou seja, o aparelho ignorado **nem recebe driver HIDAPI**. É por este segundo
  ponto que esconder o `054c:0ce6` tira o físico do caminho do rumble e da
  lightbar do jogo, não só da lista de joysticks. `SDL_ShouldIgnoreJoystick`
  (`SDL_joystick.c:3563-3579`) chama `SDL_ShouldIgnoreGamepad` no fim, depois de
  duas listas internas.

**Formato:** lista de `0xVID/0xPID` separada por vírgula. **GRAU: MÉDIA** — é o
formato documentado do hint, é o que o próprio Proton escreve na variável irmã
(3.4), e é o que este projeto usa desde sempre. O parser propriamente dito
(`SDL_LoadVIDPIDList`) não foi lido nesta sessão.

**SDL2 e SDL3 são equivalentes neste ponto.** Os dois corpos foram comparados
lado a lado; a diferença é só de nomes (`controllers` virou `gamepads`,
`SDL_bool` virou `bool`). **GRAU: ALTA.**

> Isto **promove** a nota de `daemon/launch_env.py:105-114`, que registrava
> honestamente "SUSPEITA COM MECANISMO (forte; nenhum parser do SDL foi
> executado)". O parser continua não executado — mas o **caminho de decisão**
> agora está lido linha a linha, nas duas gerações. O que falta para virar
> MEDIDO é rodar, não ler.

### 3.2 Por que ele NÃO cobre o `winebus.sys` do Proton

Porque o `winebus` não é SDL e não lê hint nenhum do SDL. **GRAU: ALTA, por
ausência conferida:** um `grep` por `SDL_GAMECONTROLLER`, `SDL_JOYSTICK` e
`IGNORE_DEVICES` em `dlls/winebus.sys/main.c` (`ValveSoftware/wine`, branch
`proton_10.0`, 1830 linhas) devolve **zero linhas**.

O que o `winebus` faz é entregar, ou não, o `hidraw` do aparelho ao mundo
Windows. E ele tem uma preferência embutida pela família Sony:

```c
    if (is_dualshock4_gamepad(vid, pid)) prefer_hidraw = TRUE;
    if (is_dualsense_gamepad(vid, pid)) prefer_hidraw = TRUE;
```

`dlls/winebus.sys/main.c:600-601`. E o predicado:

```c
static inline BOOL is_dualsense_gamepad(WORD vid, WORD pid)
{
    if (vid != 0x054c) return FALSE;
    if (pid == 0x0ce6) return TRUE; /* DualSense */
    if (pid == 0x0df2) return TRUE; /* DualSense Edge */
    return FALSE;
}
```

`dlls/winebus.sys/unixlib.h:201-207`. **A família inteira — o físico `0ce6` E o
vpad `0df2` — recebe `hidraw` por padrão.** É exatamente o que o Hefesto
afirmava por medição indireta; agora está lido no fonte.

**GRAU: ALTA.**

### 3.3 O que `PROTON_DISABLE_HIDRAW` resolve — o parser, lido

```c
    if (options.disable_hidraw) return FALSE;

    if (!RtlQueryEnvironmentVariable(NULL, L"PROTON_DISABLE_HIDRAW", 21, value, ARRAY_SIZE(value) - 1, &len))
    {
        value[len] = 0;
        if (!wcscmp(value, L"1")) return FALSE;
        swprintf(vidpid, ARRAY_SIZE(vidpid), L"0x%04X/0x%04X", vid, pid);
        if (wcscasestr(value, vidpid)) return FALSE;
    }
```

`dlls/winebus.sys/main.c:543-562`. Quatro consequências, todas **ALTA**:

1. **`PROTON_DISABLE_HIDRAW=1` nega `hidraw` a TODO aparelho.** Nunca usar.
2. A agulha é montada com o molde **WIDE** `L"0x%04X/0x%04X"` — o prefixo `0x` e
   os quatro dígitos com zero à esquerda **fazem parte da busca**.
3. A busca é `wcscasestr`, isto é, **substring, sem caixa**. Logo: a caixa é
   indiferente e o **separador é livre** — a vírgula que este projeto usa serve
   porque nada exige vírgula, e um par nunca é subcadeia de outro.
4. A variável é consultada **antes** da lista de registro e antes de
   `PROTON_ENABLE_HIDRAW` (`main.c:571-578`), então negar vence.

**Isto CONFIRMA, por leitura de fonte, o que `daemon/launch_env.py:108-116`
(a docstring de `compor_lista_vidpid`) registrava como MEDIDO por `strings(1)`.** As mesmas cadeias estão no binário
da máquina de teste: `strings -a -el` no
`Proton 10.0/files/lib/wine/x86_64-windows/winebus.sys` devolve
`PROTON_DISABLE_HIDRAW`, `PROTON_ENABLE_HIDRAW` e `0x%04X/0x%04X`
(**MEDIDO AQUI, 11/08/2026**).

**A divisão de trabalho, escrita de uma vez:**

| variável | atua sobre | esconde do jogo? | tira o `hidraw`? |
|---|---|---|---|
| `SDL_GAMECONTROLLER_IGNORE_DEVICES` | SDL (jogo nativo, e o SDL interno do Proton quando usado) | **sim** | por tabela — o aparelho ignorado não recebe driver HIDAPI |
| `PROTON_DISABLE_HIDRAW` | `winebus.sys` (jogo Windows sob Proton) | não | **sim** |

Uma não substitui a outra. Emitir só a primeira deixa o jogo Windows escrevendo
no `hidraw` do físico — a "guerra de escritores" de lightbar e rumble. Emitir só
a segunda deixa o jogo nativo vendo dois controles.

### 3.4 A mina do próprio Proton — `0x0DF2` numa lista da Valve

**MEDIDO AQUI**, nos dois Protons instalados:

```python
        if (os.environ.get("SteamGameId", 0) == "2322010" and    # God of War: Ragnarok
            os.environ.get("SteamDeck", 0) == "1"):
            # Disable hidraw for Sony DualShock and DualSense controllers.
            self.env["PROTON_DISABLE_HIDRAW"] = "0x054C/0x05C4,0x054C/0x09CC,0x054C/0x0BA0,0x054C/0x0CE6,0x054C/0x0DF2"
```

`Proton 10.0/proton`, linha 1825-1828; idêntico em `Proton 11.0/proton`, linha
1873-1876.

Três leituras, e a terceira é a que importa:

1. É **atribuição**, não acréscimo: se disparar, **substitui** o valor que o
   wrapper exportou.
2. A lista inclui `0x054C/0x0DF2` — o PID do nosso vpad. Se disparar, o vpad
   perde `hidraw`, e com ele rumble, gatilhos e lightbar do jogo. É precisamente
   o que o `_IGNORE_VALUE` em `daemon/launch_env.py:156` evita: ele leva só o
   físico e o espelho do Steam Input, nunca o `0x0DF2` do vpad.
3. **A variável não pode disparar nesta máquina**: exige `SteamDeck == "1"`, e este PC
   não é um Deck. **GRAU: ALTA** — a condição está no fonte, lida.

Fica registrado porque é a única lista da Valve, hoje, que casa com o PID que
este projeto escolheu — e porque `SteamGameId` e `SteamDeck` são variáveis de
ambiente, não hardware.

### 3.5 A escolha do PID `0x0DF2` — os efeitos colaterais que EXISTEM

O vpad se declara **DualSense Edge** (`VPAD_PRODUCT = PID_DUALSENSE_EDGE`, o `0x0DF2` do dono,
`integrations/uhid_gamepad.py:127`) para se distinguir do físico `0x0CE6` e
poder ser separado por VID/PID. A pergunta é: **o SDL trata o Edge diferente do
DualSense comum?**

**Sim, em quatro pontos.** Todos ALTA, todos lidos em
`libsdl-org/SDL` branch `main`. O predicado é
`SDL_IsJoystickDualSenseEdge` (`SDL_joystick.c:3249-3253`), que resolve por
tabela: `controller_list.h:643` mapeia `054c:0df2` para
`k_eControllerType_PS5EdgeController`.

| # | onde | o que muda para o Edge | efeito sobre o vpad |
|---|---|---|---|
| 3 | `SDL_hidapi_ps5.c:988-989` | `joystick->nbuttons = 17` em vez de 13 (as quatro paddles) | o SDL **anuncia ao jogo quatro botões que o vpad nunca vai reportar** |
| 4 | `SDL_hidapi_ps5.c:851-863` | taxa de sensores 1000 Hz por USB em vez de 250 Hz | é a divergência da taxa do giroscópio — seção 5 |

Um quinto ponto, **medido no binário da máquina de teste** e não no fonte: o banco de
mapeamentos embutido no `libSDL3.so.0` da Steam tem, para o Edge, **uma única
entrada, e a entrada é de Bluetooth**:

```
050000004c050000f20d000000010000,DualSense Edge Wireless Controller,...   (bus 0x05 = BT)
```

enquanto o DualSense comum tem cinco (`030000004c050000e60c...` para USB e
`050000004c050000e60c...` para BT). O vpad nasce `BUS_USB`
(`integrations/uhid_gamepad.py:122`), então **não casa com entrada nenhuma do
banco**. Isso não é defeito enquanto o caminho for HIDAPI (o driver PS5
sintetiza o mapeamento), mas passa a importar se algum dia o vpad DualSense for
lido pelo caminho evdev — que é o que `SDL_JOYSTICK_HIDAPI=0` faz, e é o que
este projeto já emite na máscara **Xbox** (`daemon/launch_env.py:1604`,
declarado em `:1500`).
**GRAU: MEDIDO AQUI** para o conteúdo do banco; **BAIXA** para a consequência,
que não foi exercitada.

**E há um QUINTO, medido em 17/09/2026 e maior que os outros quatro: o jogo
pode ter um ramo próprio para o Edge.** No `FICTICIO03.exe` da máquina de teste há uma cadeia de
`cmp` que classifica o aparelho por VID/PID, e `054c:0df2` cai num ramo com
código de classe **diferente** do `054c:0ce6` — ver 5-ter.4. O que esse ramo
muda no motor não foi lido; que ele EXISTE, foi. Quem escolher o PID Edge está
escolhendo, sem saber, o ramo de código que cada jogo reservou ao Edge.

**Balanço honesto:** a escolha do PID Edge continua certa pelo motivo pelo qual
foi feita (é o que permite ao `IGNORE_DEVICES` separar físico de virtual, e o
`hid_playstation` registra o vpad como DualSense completo). A escolha **não é
gratuita**: paga com quatro botões fantasmas, um nome diferente, um caminho de
rumble diferente e uma taxa declarada quatro vezes maior que a real.

---

## 4. A ordem de precedência — quem ganha quando os três veem o mesmo controle

Ordem de execução, do mais cedo para o mais tarde. Cada degrau só decide o que
o degrau anterior deixou passar.

| # | quem | o que faz | fonte |
|---|---|---|---|
| 3 | **Steam Input** | lê os controles que enxerga e cria **um espelho `28de:11ff` por controle** em `/dev/uinput` | MEDIDO AQUI, 2.2 |
| 4 | **wrapper `hefesto-launch`** | exporta as envs materializadas **imediatamente antes** do `exec` do jogo, via `env(1)` | `assets/hefesto-launch.sh` |
| 5 | **SDL do jogo** | aplica, nesta ordem: nome na blacklist → ramo do espelho do Steam → `_EXCEPT` → `IGNORE_DEVICES` | ALTA, `SDL_gamepad.c:3273-3331` |
| 7 | **jogo** | escolhe entre o que sobrou, pelos quatro critérios de 2.5 | — |

**Quem ganha o ambiente.** O degrau 4 vem **depois** do 3: a Steam monta o
ambiente do processo e o wrapper roda dentro dele, sobrescrevendo com `env(1)`
as variáveis que exporta. Logo, para as **sete** variáveis da
`ENV_ALLOWLIST` em `integrations/envs_do_lancamento.py:10-20`, **o wrapper vence a Steam**. Para qualquer
outra — e `SDL_GAMECONTROLLER_ALLOW_STEAM_VIRTUAL_GAMEPAD` é uma das variáveis, porque
**não está na allowlist** — vale o que a Steam pôs. **GRAU: ALTA** para o
mecanismo (`env(1)` e a allowlist por NOME de variável em
`assets/hefesto-launch.sh:32-37`); **NÃO MEDIDO** para o valor que a Steam põe.

### 4.1 O que o `steam_input_apps.txt` muda nessa ordem

O arquivo é `~/.config/hefesto-dualsense4unix/steam_input_apps.txt`, uma linha
por appid, `#` comenta. Três leitores, e cada um faz uma coisa diferente:

| leitor | o que a marca faz ali |
|---|---|
| o guard do Steam Input | **não** reverte o `UseSteamControllerConfig` daquele appid no `localconfig.vdf` — ou seja, o degrau 3 fica ligado para aquele jogo |
| `integrations/storm_doctor.py:277` e `:305` | o diagnóstico deixa de acusar aquele appid como conflito |
| `daemon/launch_env.py:581-609` (`steam_input_exception_appid`) | decide a **sessão da exceção** e devolve o appid do jogo; quem age na borda é o `gamepad.py` |

**O que a máscara NÃO muda mais, e isto é decisão de produto, datada.** Até 09/08 a marca
tinha um ramo próprio no arquivo de envs: o jogo marcado recebia um ambiente
diferente (sem dedup) e o vpad era **suspenso**. A decisão de
esconder o aparelho em vez de sair
matou esse ramo: hoje **o jogo marcado recebe exatamente a mesma env de
qualquer outro jogo**, e o vpad continua de pé para não derrubar o jogador 2 do
co-op junto.

**A consequência sobre a ordem de precedência é direta, e é a origem do terceiro
controle:** com o vpad vivo e o Steam Input ligado, o degrau 3 passa a enxergar
**dois** controles e a criar **dois** espelhos. A marca mudou de significado
("a entrada deste jogo vem da Steam") e o invariante voltou a valer
inteiro: *a allowlist muda QUAL dispositivo o jogo vê, nunca QUANTOS*.

**GRAU: ALTA** — é código desta árvore, e o obituário do ramo está escrito no
próprio `daemon/launch_env.py:47-58`.

---

## 5. Taxas de relatório — declarada contra real

### 5.1 Onde o SDL assume a taxa

```c
    if (ctx->sensors_supported) {
        // Standard DualSense sensor update rate is 250 Hz over USB
        float update_rate = 250.0f;

        if (ctx->device->is_bluetooth) {
            // Bluetooth sensor update rate appears to be 1000 Hz
            update_rate = 1000.0f;
        } else if (SDL_IsJoystickDualSenseEdge(ctx->device->vendor_id, ctx->device->product_id)) {
            // DualSense Edge sensor update rate is 1000 Hz over USB
            update_rate = 1000.0f;
        }

        SDL_PrivateJoystickAddSensor(ctx->joystick, SDL_SENSOR_GYRO, update_rate);
        SDL_PrivateJoystickAddSensor(ctx->joystick, SDL_SENSOR_ACCEL, update_rate);
    }
```

`SDL_hidapi_ps5.c:850-863`. **GRAU: ALTA — este é o lugar exato, e é um só.**

A taxa é **declarada por tabela**, a partir do VID/PID e do transporte.
Nenhuma linha do SDL mede o intervalo real entre relatórios para corrigi-la.

### 5.2 O que exatamente quebra

O número entregue por `SDL_PrivateJoystickAddSensor` é o que o jogo lê em
`SDL_GetGamepadSensorDataRate`. Um jogo que integre velocidade angular usando
essa taxa como `dt` — em vez de usar o carimbo de tempo que vem no próprio
relatório — multiplica o resultado pela razão entre declarada e real.

O vpad deste projeto declara **Edge** por construção, e portanto recebe
**1000 Hz**; ele entrega os relatórios do controle físico, que por USB são
**~250 Hz**. **A razão é 4.**

**Quem NÃO é afetado:** o jogo que integra pelo `sensor_timestamp` do relatório
(bytes 27-30, unidade 0,33 µs — o campo que a canônica do DualSense documenta
no §6), porque aí o `dt` é medido e não suposto. O SDL entrega esse carimbo
convertido, e é o caminho recomendado.

**Quem É afetado:** quem chama `SDL_GetGamepadSensorDataRate` e usa o valor como
período fixo. Quantos jogos fazem isso, **não se sabe**.

### 5.3 O que continua NÃO MEDIDO — e o método do ensaio

**Nada disto é medição.** É leitura do código que **decide** a taxa declarada.

**O que MUDOU em 11/08:** a taxa do **controle físico** passou a ser medida —
cabo **250,0 Hz exatos** por três métodos concordantes, rádio em rajadas com
sustentado entre 38 e 392 Hz, e **nunca** os 1000 Hz que o SDL declara (ver
[driver-hid-playstation.md](driver-hid-playstation.md)).

**O que continua sem medição é outra coisa:** a taxa que o **vpad** entrega ao
jogo, que não é obrigatoriamente a do físico — entre os dois há o espelho de
motion e o poll do daemon (o rate-limit de 250 Hz do espelho saiu em 03/11/2026: toda amostra distinta chega). E
continua não havendo linha nesta árvore que reconcilie a taxa declarada com a
entregue: nem conversão, nem aviso, nem um número guardado.

O ensaio que fecha, e o método é metade dele:

1. abrir um jogo (ou um programa de teste) **com a SDL3 que a Steam distribui** —
   `~/.steam/debian-installation/steamrt64/libSDL3.so.0`, hoje
   `SDL-release-3.4.0-1163-g2d7f30078`. Medir contra a `libSDL2` do sistema já
   produziu, neste projeto, um alarme falso inteiro;
2. ler `SDL_GetGamepadSensorDataRate` — deve dizer 1000;
3. contar eventos `SDL_EVENT_GAMEPAD_SENSOR_UPDATE` do giroscópio por segundo,
   por trinta segundos — a expectativa é ~250;
4. a razão entre (2) e (3) é o número que falta.

Enquanto ele não vier, o grau desta seção é **NÃO MEDIDO**, e a frase honesta é
*"não medido"*.

> **A taxa do giroscópio é uma divergência registrada, não um trabalho em
> curso.** A correção já está registrada na
> [canônica dos externos](externos-referencia-canonica.md) e na
> [canônica do DualSense](dualsense-referencia-canonica.md).

**O irmão já medido, no aparelho vizinho:** o Pro Controller **declara** 8 ms no
comentário do driver e 15 ms no default, e **entrega** 11,2 ms — medido três
vezes em 07/08. É a mesma família de defeito com um segundo aparelho e um número
real. Isso torna a hipótese plausível; **não** a prova aqui.

---

## 5-bis. Os sensores do vpad por versão de SDL — o zero que era da biblioteca

**Acrescentada em 13/09/2026.**
É a armadilha da 0.2 pela segunda vez: a medição de 10/09 mediu o giroscópio do
vpad contra a `libSDL2` do sistema e concluiu que o jogo recebia zero em Modo
Virtual. As bibliotecas que os jogos da Steam carregam entregam.

**O método desta seção.** Sonda só-leitura no host, com o vpad P1 vivo e só o
controle do rádio na mesa: `SDL_JOYSTICK_HIDAPI=0` e `SDL_HIDAPI_LIBUSB=0` em
toda corrida, nenhum `hidraw` aberto, nenhum `EVIOCGRAB`, nenhum contêiner do
Steam Linux Runtime iniciado. O instrumento é
`scripts/ensaios/o_jogo_para_de_ver_o_giro.py --so-medir`, que acha as
bibliotecas na instalação e lê a revisão de cada uma por `SDL_GetRevision`. As
linhas de fonte são do `libsdl-org/SDL`, na tag citada em cada linha.

### 5-bis.1 O que cada biblioteca entrega

Dois segundos por biblioteca, `SDL_ACCELEROMETER_AS_JOYSTICK=0`, no nó do vpad.
**GRAU: MEDIDO AQUI, 13/09/2026.**

| biblioteca | revisão (`SDL_GetRevision`) | o HIDAPI lista o vpad? | `HasSensor` pelo evdev | giros distintos |
|---|---|---|---|---|
| libSDL2 2.30.0, sistema Ubuntu | `Ubuntu 2.30.0+dfsg-1ubuntu3.1` | não | sim, só com a dica em 0 | 162 |
| libSDL2 2.32.10, scout (`ubuntu12_32/steam-runtime`) | `SteamRT 2.32.10+dfsg-4+steamrt1.1+srt1` | não | sim | 144 |
| libSDL2 2.32.10, `sdl2-classic` do sniper e do soldier | `SteamRT 2.32.10+dfsg-4+steamrt3.1` e `+steamrt2.1` | não | sim | 141 e 143 |
| SDL3 3.4.14, sniper, SLR 4 e soldier | `SteamRT 3.4.14+ds-1+steamrt3.1`, `+steamrt4.1` e `+steamrt2.1` | sim | sim | 134 a 157 |
| sdl2-compat 2.32.70, sniper, SLR 4 e soldier | `SteamRT 2.32.70+ds-1~steamrt3.2`, `~steamrt4.1` e `~steamrt2.2` | sim | sim | 126 a 149 |

Na mesma corrida, o nó «Motion Sensors» do vpad, lido direto, entregou 116
valores distintos de giro em 1 s. O `hidraw` do vpad é `0660` com a permissão
da sessão; o do físico, em Virtual, `0600`.

### 5-bis.2 A dica, nos dois sentidos

`HasSensor(GYRO)` e giros distintos em 2 s, no vpad. **GRAU: MEDIDO AQUI,
13/09/2026.**

| biblioteca | sem a variável | `=1` | `=0` |
|---|---|---|---|
| libSDL2 2.30.0, sistema | False, 0 | False, 0 | True, 162 |
| libSDL2 2.32.10, scout | True, 145 | False, 0 | True, 150 |

A leitura: `=0` cura a 2.30.0 e é inócua na 2.32.10, no SDL3 e no sdl2-compat
(5-bis.1). Um `=1` que chegasse ao jogo por outro caminho quebraria até a
2.32.10; o wrapper vence o ambiente da Steam para as variáveis da allowlist
(seção 4), e por isso o `0` entra em toda variante do `compose_env`. **Por que
a 2.32.10 sem a variável se comporta como `=0`** não foi lido no fonte: **NÃO
MEDIDO**.

### 5-bis.3 Por que a SDL2 clássica não lista o vpad no HIDAPI

- `hidapi/linux/hid.c:601-630` (`release-2.30.0`; `diff` vazio contra
  `release-2.32.10`): o `hid_enumerate` só aceita o `hidraw` de barramento USB
  que tenha ancestral `usb_device`. O vpad `uhid` mora em
  `/sys/devices/virtual/misc/uhid/` e sai da lista. **ALTA** para o código;
  **MEDIDO AQUI** o endereço.
- `hidapi/linux/hid.c:553-556` (`release-2.30.0`): `access(R_OK|W_OK)` antes de
  listar. É por isso que o físico em Virtual, `0600`, também some da SDL2
  clássica. **ALTA.**
- SDL3: `hidapi/linux/hid.c:799-807` (`release-3.4.0`) aceita os `uhid` de
  barramento USB. **ALTA.** E o filtro `SDL_HIDAPI_ENUMERATE_ONLY_CONTROLLERS`
  vem ligado: com ele o 3.4.14 lista 2 nós, os dois DualSense; desligado, 17
  entradas em 6 nós. **MEDIDO AQUI.**
- O sdl2-compat devolve o registro na forma da SDL2, sem `bus_type`. **MEDIDO
  AQUI.**

### 5-bis.4 Como o movimento chega sem HIDAPI, e o patch da Ubuntu

- `joystick/SDL_gamecontroller.c:2117-2121` (`release-2.30.0`): o nome terminado
  em « Motion Sensors» é recusado como controle. **ALTA.**
- `joystick/linux/SDL_sysjoystick.c:487-506` (`release-2.30.0`): o mesmo nó
  entra como sensor; `:1528-1580` casa o sensor ao joystick pelo `EVIOCGUNIQ`, e
  `:1405-1442` liga o par ao abrir. **ALTA.**
- O patch `avoid-opening-non-joystick-devices` da Ubuntu (LP #2085140, igual ao
  upstream `release-2.30.12`): o `IsSensor` de
  `joystick/linux/SDL_sysjoystick.c:347-358` (`release-2.30.12`) passa a exigir
  a classe udev ACCELEROMETER, e `core/linux/SDL_udev.c:426-430` da 2.30 converte
  `ID_INPUT_ACCELEROMETER` em JOYSTICK enquanto `SDL_ACCELEROMETER_AS_JOYSTICK`
  estiver em 1. O nó de movimento nunca entra na lista de sensores, e o jogo
  ouve `HasSensor=False`. **ALTA** para o código; **MEDIDO AQUI** a entrada
  `2.30.0+dfsg-1ubuntu3.1` no `changelog.Debian.gz` do pacote.
- O subsistema de joystick chama exatamente `SDL_hid_enumerate(0, 0)`
  (`joystick/hidapi/SDL_hidapijoystick.c:1102-1104`, `release-2.30.0`), e o
  registro traz os três ints de interface antes de `next`
  (`include/SDL_hidapi.h:112-121`; no SDL3, também o `bus_type`, em
  `include/SDL3/SDL_hidapi.h:146-154`). Uma struct sem eles para a lista no
  primeiro item — foi o que o ensaio fez até 13/09. **ALTA.**

### 5-bis.5 O que isto NÃO mede

- o HIDAPI **ligado** no sdl2-compat, que abre o `hidraw` do vpad pelo driver PS5 e
  escreve efeitos ao abrir (no SDL3, a §5-bis.6);
- o contêiner do Steam Linux Runtime por dentro, onde o SDL enumera por outro
  caminho;
- o vpad que nasce com o jogo já aberto (co-op, troca de máscara, reconexão) na
  2.32.10 — pelo fonte, o callback do udev exige a classe JOYSTICK, e ele
  nasceria sem giroscópio;
- quatro vpads, o cabo, o caminho do Proton e **qual SDL cada jogo carrega de
  fato**. No estudo de 13/09, nenhum jogo instalado nesta máquina trazia
  `libSDL2` ou `libSDL3` próprio: o ganho da dica fica para quem embute uma
  2.30.x.

**GRAU: NÃO MEDIDO** nas quatro. É a linha 10 da seção 7.

### 5-bis.6 O HIDAPI ligado no SDL3 — o que o Vita3K e o shadPS4 recebem (16/10/2026)

**Acrescentada em 16/10/2026.** A 5-bis.1 mediu o SDL3 LISTANDO o vpad com o HIDAPI
desligado. Os emuladores que embutem o SDL3 (Vita3K, shadPS4) o têm LIGADO, e é outro
caminho: o driver PS5 do HIDAPI abre o `hidraw` do vpad. O instrumento é
`scripts/ensaios/o_jogo_para_de_ver_o_giro.py --jogador P1..P4 --lib <libSDL3>`; esta seção
diz o que dele já está medido, o que é fonte e o que só o ensaio no aparelho fecha.

| biblioteca | revisão | quem a carrega | grau |
|---|---|---|---|
| SDL3 3.4.14, sniper (`var/tmp` do runtime) | `SDL-release-3.4.14-0-g147a8ee32 (SteamRT 3.4.14+ds-1+steamrt3.1+bsrt3.1)` | jogo no sniper | MEDIDO AQUI (eventos e API, joystick virtual) |
| SDL3 3.4.16, soldier (`var/tmp` do runtime) | `SDL-release-3.4.16-0-gfa2c02bb6 (SteamRT 3.4.16+ds-1+steamrt2.1+bsrt2.1)` | jogo no soldier | MEDIDO AQUI (idem) |
| SDL3 3.4.16, `files/lib` dos runtimes 3 e 4 | `SDL-release-3.4.16-0-gfa2c02bb6` (`steamrt3.1+bsrt3.1` e `steamrt4.1+bsrt4.1`) | jogo nesses runtimes | MEDIDO AQUI: a classe da sonda enumerou, abriu, ligou os sensores e leu os três eventos |
| SDL3 3.4.16 **estática** no Vita3K | `external/sdl` em `fa2c02bb` | o Vita3K | ALTA (fonte); o AppImage não foi medido |
| SDL3 3.5.0-dev no shadPS4 | `d5af35e3` | o shadPS4 | ALTA (fonte); layouts do 3.5.0 NÃO MEDIDOS |

**MEDIDO AQUI, 16/10/2026, com um joystick VIRTUAL do próprio SDL (nenhum aparelho, nenhum
`hidraw`, `SDL_VIDEODRIVER=dummy`, sem `DISPLAY`).** O `SDL_Event` do SDL3 tem 128 bytes,
little-endian, e os layouts que a sonda lê são estes:

| evento | tipo | layout (`struct`) |
|---|---|---|
| botão baixo / cima | `0x651` / `0x652` | `<IIQIBB`: tipo, reservado, carimbo, `which`, botão, baixo |
| toque baixo / move / cima | `0x656` / `0x657` / `0x658` | `<IIQIiifff`: …, `which`, touchpad, dedo, x, y, pressão |
| sensor | `0x659` | `<IIQIi3f4xQ`: …, `which`, sensor, dado[3], 4 de enchimento, **`sensor_timestamp` em ns no deslocamento 40** (lido 123456789 exato) |

O clique do touchpad é `SDL_GAMEPAD_BUTTON_TOUCHPAD = 20` (`SDL_GetGamepadStringForButton(20)`
dá `touchpad`). Um virtual com um touchpad de dois dedos, giro e acelerômetro responde
`SDL_GetNumGamepadTouchpads = 1`, `SDL_GetNumGamepadTouchpadFingers = 2` e `HasSensor` verdadeiro
nos dois. **O SDL3 não dá o serial pelo id**: `SDL_GetGamepadSerial` só existe com o gamepad
aberto, e num virtual devolve vazio. Por isso a sonda escolhe ANTES de abrir: pega
`SDL_GetGamepadPathForID`, lê o `HID_UNIQ` do `hidraw` em `/sys/class/hidraw` e abre o id cujo
`UNIQ` é o do vpad pedido; depois da abertura confere o serial e o par `(st_dev, st_ino)` do
`SDL_GetGamepadPath` contra o nó do vpad no estado completo do daemon. O serial se compara pelos
dígitos: o driver PS5 o reescreve com o feature 0x09 no formato `02-fe-…`, com hífen
(`HIDAPI_DriverPS5_InitDevice`, `release-3.4.16`), e o `UNIQ` vem com dois-pontos.

**Pelo FONTE (grau ALTA, lido no `libsdl-org/SDL`, ainda sem medida no aparelho):**

- O driver PS5 do HIDAPI renomeia todo Sony `0df2` para «DualSense Edge Wireless Controller»
  e regrava o CRC do GUID com o CRC desse nome. Barramento, VID, PID e versão saem iguais:
  **os quatro vpads têm o MESMO nome e o MESMO GUID**; só o serial (o `UNIQ`) e o caminho
  diferem. Quem guarda controle por GUID (o Vita3K) abre o primeiro da enumeração e ignora os
  outros três; a ordem é a da enumeração do hidapi, e um vpad recriado vai para o fim.
- Ao enumerar, o SDL3 abre o `hidraw` de TODO aparelho que tem driver e o mantém aberto,
  descartando os relatórios de quem não tem gamepad aberto. A escrita (modo estendido, cor da
  barra pelo índice de jogador, luzes de número) só vai ao vpad aberto.
- Ao fechar o gamepad, a cor e o número NÃO voltam: o `hid_playstation` abre o `hidraw` no
  probe, então o `UHID_OPEN` chega uma vez, no nascimento do vpad, e o `UHID_CLOSE` só na
  remoção; abrir e fechar o `hidraw` não gera evento no `uhid`.

**O que a sonda mede e o ensaio no aparelho fecha (NÃO MEDIDO ainda):** a identidade (nome e GUID iguais,
serial distinto), os `hidraw` dos quatro abertos pelo processo (`/proc/<pid>/fd` casado por
inode), a escrita só no escolhido (`output_count`, `lightbar_replicas` e `player_led_replicas`
de cada vpad antes, durante e depois), um touchpad de dois dedos, giro e acelerômetro, `|acel|`
parado em 9,8 ± 0,5 m/s², nenhum intervalo de `sensor_timestamp` acima de 0,1 s (o teto em que
o Vita3K descarta a amostra) e, com o dedo, eventos de toque e o clique. A prova abre o vpad com o
HIDAPI ligado, o que ESCREVE no aparelho: roda só com o aparelho liberado para escrita, e com
`--hidapi 0` (só para a mordida) o laudo reprova, porque sem HIDAPI o vpad é evdev e não há
touchpad.

---

## 5-ter. O caminho do PROTON para a IMU — medido com o jogo do usuário (17/09/2026)

**Acrescentada em 17/09/2026**, depois da queixa de uso de que, num
jogo com controle por movimento (FICTICIO03), o controle não respondeu na hora
da prova.

A 5-bis mede o **SDL do host**. O FICTICIO03 não carrega SDL nenhum — não há
`SDL2.dll` nem `SDL3.dll` na pasta do jogo e nenhuma cadeia `SDL_Joystick` no
executável — e é um jogo Windows sob Proton. O caminho dele é outro, e é este.

**O método desta seção.** Leitura passiva no host, com o daemon do usuário vivo, o
controle no rádio e **o jogo fechado**: nenhuma janela abriu, nenhum serviço
reiniciou, nenhum `EVIOCGRAB`, nenhuma escrita em perfil, em `.vdf` ou em
`launch_env`. As fontes são `/proc/bus/input/devices`, `/sys`, `open()` em modo
leitura nos nós evdev e no `hidraw` do NOSSO vpad, `daemon.state_full` pelo
socket de IPC, `journalctl --user` e busca de agulhas em binário por blocos. A
única escrita de fio foi **um** `HIDIOCGFEATURE` do report `0x05` no `hidraw`
do nosso vpad — o mesmo GET_REPORT que o probe do driver e o jogo já fazem.

### 5-ter.1 O caminho do byte, ponta a ponta

**GRAU: MEDIDO AQUI** em cada degrau, com a medição do degrau ao lado.

| # | degrau | o que se mediu |
|---|---|---|
| 1 | DualSense físico no rádio → `hid_playstation` | `054c:0ce6`, bus `0x0005`; nós `event12` (gamepad), **`event13` (Motion Sensors)**, `event14` (Touchpad) e `hidraw0` |
| 2 | o daemon lê o `hidraw` cru pelo broker e copia `raw[base+15 : base+40]` VERBATIM | `journal`: `motion_reader_started path=/dev/hidraw0` + `uhid_motion_streaming on=True` |
| 3 | `forward_motion` escreve a janela em `payload[15:40]` do report `0x01` e emite no `/dev/uhid` | `integrations/uhid_gamepad.py`, `_MOTION_WINDOW` e `forward_motion` |
| 4 | `hid_playstation` faz bind no vpad e publica os nós dele | `054c:0df2`, bus `0x0003`; `event11`, **`event16` (Motion Sensors)**, `event17`, `event29` e **`hidraw5`** |
| 5 | `winebus.sys` do Proton prefere `hidraw` para a família Sony e entrega o device ao lado Windows | o predicado está lido em 3.2; o carimbo, em 5-ter.3 |
| 6 | o jogo lê o report cru pela `HID.DLL` | as importações estão em 5-ter.4 |

**A permissão decide quem o Proton alcança, e a permissão é assimétrica:** `hidraw0`
(o FÍSICO) está `crw------- root root`, sem ACL; `hidraw5` (o VPAD) está
`crw-rw----` **com** a ACL da sessão. Quem roda como o usuário abre o segundo e não
abre o primeiro. É o mesmo `0600` que a 5-bis.3 já tinha registrado como a
razão de o físico sumir da lista do HIDAPI da SDL2 clássica.

**Os dois nós de movimento têm descritor idêntico**, medido pelo `evdev`:
`ABS_X/Y/Z` em ±32768 com `resolution` 8192 (LSB por g) e `ABS_RX/RY/RZ` em
±2097152 com `resolution` 1024 (LSB por grau/s). Nada de escala se perde no
espelho.

### 5-ter.2 As três taxas, na MESMA janela — e os 37% que ficavam em aberto

Três instrumentos passivos abertos ao mesmo tempo, `select()` num laço só,
janela de **12,02 s**, controle parado no rádio. **GRAU: MEDIDO AQUI,
17/09/2026.**

| o que se contou | conta | taxa |
|---|---|---|
| `SYN_REPORT` no «Motion Sensors» do FÍSICO (`event13`) | 8.124 | **675,8 Hz** |
| `SYN_REPORT` no «Motion Sensors» do VPAD (`event16`) | 2.986 | **248,4 Hz** |
| pacotes no `hidraw` do VPAD (`hidraw5`) | 2.986 | **248,4 Hz** |

**Os dois canais do vpad entregam o MESMO número** — 2.986 contra 2.986. Não há
perda entre o espelho e o jogo: o evdev e o `hidraw` do vpad são a mesma
emissão vista de dois lados.

E 248,4 Hz era o teto: `MOTION_EMIT_MAX_HZ = 250.0`
(`core/physical_report_reader.py`). A razão 248,4/675,8 dá **36,8%** — que é o
mesmo "~37%" que a medição de 16/08/2026 achou (7.231 contra 19.435) e deixou
escrito no `mapa-controles.csv` como *"ninguém sabe se é decimação legítima ou
perda"*. **É decimação legítima, e é a que o usuário decidiu manter em 19/08**, com o
preço na mesa: sem o teto, quatro vpads em co-op seriam ~3.200 `writes/s` no
`/dev/uhid`. A linha do mapa foi substituída.

> **NOTA DATADA — 03/11/2026: o teto saiu.** A decimação de 19/08 deixou de ser
> legítima quando a Forja (SDL3 3.4.14) mediu, na partida de 02/11, o que a decimação
> custava pelo rádio: a rajada de k reports em 4 ms chegava ao jogo como um só, e
> dois controles na mesma partida deram 247 e 178 Hz. O reader agora entrega
> toda amostra distinta pelo carimbo do sensor, e as pontas (`lidos`,
> `pulados_no_ar`, `duplicados`, `entregues`) saem no diário por sessão de jogo.
> A medida e o custo moram na
> [referência canônica](dualsense-referencia-canonica.md), §5.

Na mesma janela, 3 s de `hidraw5` isolados: **747 pacotes, todos report `0x01`**,
com **211** tuplas de giro distintas, **745** de acelerômetro e **747**
`sensor_timestamp` distintos. O dado é vivo, não é cache.

### 5-ter.3 O que o `winebus` recebe — o carimbo

`/sys/class/hidraw/hidraw5/device/uevent`, **MEDIDO AQUI**:

```
DRIVER=playstation
HID_ID=0003:0000054C:00000DF2
HID_NAME=DualSense Wireless Controller (Hefesto P1)
HID_PHYS=hefesto-vpad
```

É exatamente o par que `scripts/ensaios/o_jogo_no_log_do_proton.py` procura no
log do Wine (rota A). E o **report descriptor** do vpad (289 bytes, lido em
`/sys/class/hidraw/hidraw5/device/report_descriptor`) é o canônico do DualSense
USB: report `0x01` com seis eixos de 8 bits, o hat, quinze botões e um bloco
**vendor `0x22` de 52 bytes**. A IMU viaja dentro desse bloco opaco — não há
usage HID de sensor no descritor, exatamente como no DualSense de verdade.
Quem ler o report por offset acha o giroscópio; quem esperar um sensor
declarado não acha. **GRAU: MEDIDO AQUI** para os bytes.

### 5-ter.4 O que o FICTICIO03 faz com ele — lido no binário

`FICTICIO03.exe`, 378.448.800 bytes, varredura de agulhas por blocos.
**GRAU: MEDIDO AQUI, 17/09/2026.**

| agulha | n | leitura |
|---|---|---|
| `HID.DLL`, `HidD_GetAttributes`, `HidD_GetPreparsedData`, `HidP_GetCaps`, `HidD_GetFeature` | 1 cada | **lê o report CRU** |
| `SetupDiGetClassDevs`, `SetupDiEnumDeviceInterfaces` | 2 cada | enumera pela interface HID |
| `DirectInput8Create`, `GetRawInputData` | 1 cada | os dois caminhos velhos também estão |
| `XInputGetState`, `XInputGetCapabilities`, `xinput1_3/1_4/9_1_0` | **0** | **não importa XInput** |
| `SDL_Joystick` | 0 | não embute SDL |
| `SteamInput006` | 1 | fala Steam Input — mas o `localconfig.vdf` da máquina de teste tem `UseSteamControllerConfig` **0** para o appid |
| `Gyroscope` · `MotionSensor` · `Accelerometer` · `PS5` | 9 · 14 · 12 · 509 | o motor tem movimento e conhece o aparelho |

**E ele tem uma tabela de VID/PID, com o PID do NOSSO vpad dentro.** Em
`0x05960ec3` há uma cadeia de comparação: `mov eax, [r8+0x14]` seguido de seis
`cmp eax, imm32` — `054c:05c4`, `054c:09cc`, `054c:0ba0` (a família DS4, que
recebe `mov ebx, 1`), `054c:0ce6` e `054c:0e5f` (que recebem `mov ebx, 2`) e
**`054c:0df2`**, o DualSense Edge, que recebe **`mov ebx, 4`** e um
`or [rsi+8], ebx`.

Duas leituras, e a segunda é uma ressalva:

1. **O jogo RECONHECE o vpad.** O PID Edge que este projeto escolheu não cai no
   genérico: ele casa uma entrada própria. **GRAU: MEDIDO AQUI** para os bytes.
2. **Ele o põe numa CLASSE só dele** — `4`, diferente da do DualSense comum. O
   que essa classe muda no motor **não foi lido**: seria preciso desmontar o
   consumidor do `ebx`, ou abrir o jogo. **GRAU: NÃO MEDIDO.** É a linha 11 da
   seção 7, e a seção nasce desta seção.

**O jogo ABRIU o nosso vpad, e escreveu nele.** Journal do daemon do usuário, dentro
da sessão do FICTICIO03 (01:39:08 → 01:47:01 de 17/09): às 01:39:38,
`uhid_replica_ativa categoria=trigger_right` e `categoria=trigger_left`. Isso
só acontece quando o jogo manda output report de gatilho adaptativo no
`hidraw` do vpad. Logo, no instante da queixa de uso, **o jogo tinha o nosso
aparelho na mão e falava DualSense com ele** — e a janela de motion estava
fluindo (`uhid_motion_streaming on=True` desde 01:38:08, `on=False` só às
01:50:12). **GRAU: MEDIDO AQUI**, no journal.

### 5-ter.5 A calibração canônica NÃO é a causa — a hipótese caiu

O vpad responde o feature `0x05` (calibração da IMU) e o `hid_playstation`
usa os campos como divisores. Quando o backend sabe ler o `0x05` da unidade
física, o vpad carimba o da unidade no lugar do canônico do blueprint
(`uhid_calibration_por_unidade` no journal). **O vpad que serviu a sessão de
01:39 nasceu às 00:54:51 SEM esse carimbo** — respondeu o canônico.

Era um suspeito. Medido, ele cai. `HIDIOCGFEATURE` do `0x05` no `hidraw5` de
agora (que tem o carimbo por unidade) contra o `CANONICAL_FEATURE_0X05` do
`integrations/uhid_blueprint.py`:

| campo | da unidade | canônico | delta |
|---|---|---|---|
| `gyro_pitch_bias` | 5 | 23 | −18 |
| `gyro_yaw_bias` | 13 | −3 | +16 |
| `gyro_roll_bias` | 1 | −4 | +5 |
| `gyro_pitch_plus` | 8.856 | 8.867 | −11 |
| `gyro_speed_plus` / `minus` | 540 | 540 | 0 |
| `acc_y_plus` | 8.095 | 8.049 | +46 |

O maior desvio de giro é **23 LSB sobre um span de ~8.850** — menos de 0,3% —
e os dois divisores de velocidade angular são **idênticos**. A calibração por
unidade é um refinamento de mira, não a diferença entre haver e não haver
movimento. **GRAU: MEDIDO AQUI.**

### 5-ter.6 O caminho `xbox` é ZERO IMU — e é a única forma medida de perdê-la

Não é novidade de mecanismo (a 1.5 já explica por que o pacote do Xbox 360 não
tem onde pôr um giroscópio); é o tamanho do buraco no produto que precisa estar
escrito aqui.

O vpad `uinput` declara **oito** eixos e nada mais: `ABS_X`, `ABS_Y`, `ABS_RX`,
`ABS_RY`, `ABS_Z`, `ABS_RZ`, `ABS_HAT0X`, `ABS_HAT0Y`
(`integrations/uinput_gamepad.py`, `_capacidades_padrao`). Não há nó «Motion
Sensors», não há `hidraw`, não há report `0x01`. Quem cai nesse canal perde a
IMU **inteira**, e o `PROTON_DISABLE_HIDRAW` não tem o que negar porque não há
`hidraw` nenhum.

E o canal não sai só da máscara: sai do PAR. `quer_uhid`
(`integrations/virtual_pad.py`) exige máscara `dualsense` **e** caminho
`dualsense`. Com o caminho `xbox`, a máscara `dualsense` **também** cai no
`uinput` — e o `state_full` não chama isso de degradado, porque é escolha.

**Medido em 17/09/2026:** entre `01:54:48` e `03:32:23` o journal
registra `gamepad_emulation_started caminho=xbox` — **1 h 37 min** em que
nenhum jogo teria recebido giroscópio, e nada na tela diz isso. E o disco
guarda a escolha: `~/.config/hefesto-dualsense4unix/gamepad_caminho.flag`
contém `xbox`, gravada às 01:54, enquanto o `daemon.state_full` de agora
responde `caminho: dualsense`.

**A divergência é DESENHO, não defeito:** `_guardar_o_caminho`
(`daemon/subsystems/gamepad.py`) só persiste com `origin == "manual"`, e a volta
das 03:32 veio de `origin=launch` — *"um perfil trocando de caminho não vira a
escolha do usuário em disco"*. A consequência, até 27/09, era que o **próximo boot
do daemon** relia a flag e subia o vpad no `uinput`: o giroscópio sumia sem que
ninguém tivesse mexido em nada, até um jogo com ponte confirmada em
`gamepad/dualsense` reabrir o canal. **Desde 28/09**
a flag guarda a origem (`{caminho, origem,
quando}`, lida por `utils/session.load_gamepad_caminho_com_origem`), o `xbox`
legado sem origem é devolvido uma vez, e o boot aplica o modo do perfil que
restaura antes do primeiro pad.

### 5-ter.7 O que o GE-Proton 11-6 faz por appid — e o que ele não faz aqui

O FICTICIO03 roda em `GE-Proton11-6-x86_64`
(`~/.steam/steam/logs/compat_log.txt`: *"Mapping AppID 3357650 to tool
GE-Proton11-6-x86_64 with priority 250"*, 17/09 01:51). O script `proton` dele
tem três listas por appid que mexem em entrada, e **o FICTICIO03 não está em
nenhuma**. **GRAU: MEDIDO AQUI**, no arquivo instalado:

| variável | o que a variável faz | quantos appids | o FICTICIO03? |
|---|---|---|---|
| `PROTON_SONY_HIDRAW_XINPUT` | remapeia o `hidraw` Sony para XInput *"para imitar o Xbox"* | 18 | não |
| `PROTON_SONY_DUALSENSE_AS_DUALSHOCK4` | finge um DS4 em jogos que não sabem DualSense/Edge | 21 | não |
| `PROTON_STEAMINPUT_FALLBACK` (+ `PROTON_SONY_HIDRAW_XINPUT`) | para jogos que *"dependem de action manifests do Steam Input"* | 3 | não |

**A terceira lista é a que importa para esta queixa**, e o motivo é de
parentesco: a lista contém **Monster Hunter Wilds (2246340)**, que é a MESMA RE
Engine do FICTICIO03. O comentário do GE diz, com todas as letras, que esses
jogos dependem do Steam Input e precisam da ponte XInput para funcionar; e o
`localconfig.vdf` da máquina de teste tem `UseSteamControllerConfig = 0` para o FICTICIO03.
**Isto é indício, não medição** — nenhum ensaio ligou as duas coisas neste
jogo. **GRAU: BAIXA.**

O bloco da Valve que zeraria o `hidraw` do `0x0DF2` (3.4) continua exigindo
`SteamDeck == "1"` no GE-Proton 11-6 também, e não dispara nesta máquina.
**GRAU: ALTA**, lido no arquivo.

**Não existe "Proton 11.7" nesta máquina.** Os compat tools instalados são
`Proton 10.0` (`proton-10.0-4b`), `Proton 11.0` (`proton-11.0-2c-x86_64`),
`Proton - Experimental` (`experimental-11.0-20260910b`), `Proton Hotfix` e
`GE-Proton` 10-34, 11-1, 11-3 e **11-6**. Quem for medir "a 11.7" diga primeiro
qual é: **NÃO MEDIDO**.

### 5-ter.8 A env por appid do FICTICIO03 está ATRASADA — medido, e é nosso

`~/.local/state/hefesto-dualsense4unix/launch_env/steam_app_3357650.env`, no
disco do usuário às 03:39:57 e não reescrito desde:

```
# estado: perfil nativo | native=True emulacao=False mascara=dualsense backends=[]
#         | vivo: native=False emulacao=True mascara=dualsense backends=['uhid']
__GL_SHADER_DISK_CACHE=1
__GL_SHADER_DISK_CACHE_SKIP_CLEANUP=1
SDL_GAMECONTROLLER_USE_BUTTON_LABELS=0
SDL_ACCELEROMETER_AS_JOYSTICK=0
```

O `ficticio03.json` da máquina de teste voltou de `kind: native` para `kind: gamepad` às
**03:42:55** (há cópia datada em `.historico/ficticio03/`), e o journal **não tem
nenhum `launch_env_materializado` depois de 03:39:57.749**. Os outros três
arquivos por appid do mesmo instante trazem
`PROTON_DISABLE_HIDRAW=0x054C/0x0CE6` e
`SDL_GAMECONTROLLER_IGNORE_DEVICES=0x054c/0x0ce6,0x28de/0x11ff`; o do FICTICIO03
**não traz nenhum dos dois**, porque foi escrito a partir do perfil Nativo.

Consequência, pela divisão de trabalho da 3.3: no próximo lançamento o jogo
**não** recebe a negação de `hidraw` do físico. Aqui isso é inerte pela
permissão (`hidraw0` é `0600`), mas a env que o wrapper exporta deixou de
descrever o aparelho — e é exatamente o caso de *"o instrumento responde sobre
outra coisa que não o produto"*. **GRAU: MEDIDO AQUI** para a divergência;
**NÃO MEDIDO** de quem é a materialização que faltou.

### 5-ter.9 O que esta seção NÃO mede

- **o jogo aberto.** Tudo aqui foi medido com o FICTICIO03 fechado, por ordem: a
  prova final é abrir o jogo e contar `process_hid_report` no log do Wine
  (`scripts/ensaios/o_jogo_no_log_do_proton.py`) com `PROTON_LOG=+hid`;
- **o que a classe `4` do Edge muda dentro do motor** (5-ter.4);
- **se o `hidraw` do físico, negado, reaparece pelo caminho evdev do
  `winebus`.** O `SDL_GAMECONTROLLER_IGNORE_DEVICES` não alcança o `winebus`
  (3.2, por ausência conferida) e o `PROTON_DISABLE_HIDRAW` só tira o `hidraw`.
  Se o `winebus` enumera os nós evdev do físico assim mesmo, o jogo vê um
  segundo controle — sem giroscópio e mudo, porque o daemon o tem em
  `EVIOCGRAB`. Ninguém mediu;
- **o transporte.** Tudo aqui é o controle no RÁDIO. No cabo o físico entrega
  250,88 Hz contra os 675,8 Hz medidos aqui, e a razão contra o declarado muda.

---

## 6. O rumble pela pilha do Steam Input

**ESTE DEFEITO ESTÁ ABERTO E SEM CAUSA PROVADA.** Cinco suspeitos já caíram
(a regressão nossa, o wrapper, a máscara, a caixinha do Steam Input, o dongle);
o registro canônico é o
estado da noite de 17/09, §6, e o método de isolamento é o
[METODO-DE-ISOLAMENTO](../method/METODO-DE-ISOLAMENTO.md).

**Esta seção não escolhe causa.** A seção documenta o caminho do rumble em cada
camada para **estreitar a busca** — e derruba um sexto suspeito.

### 6.1 Os três caminhos, e eles não se parecem

| máscara / modo | como o pedido do jogo chega | o que carrega |
|---|---|---|
| **Xbox 360** (`045e:028e`, evdev) | `EVIOCSFF` / `write` de `ff_effect` no evdev do vpad; nós convertemos e escrevemos no físico | dois `u16` (strong, weak) e nada mais |
| **DualSense** (`054c:0df2`, uhid) | `write` no `hidraw` do vpad, report `0x02` de saída; chega a nós como `UHID_OUTPUT` | os 47 bytes do report comum, com **três** bytes de flags |
| **Modo Nativo** (sem vpad) | o jogo escreve direto no `hidraw` do físico | idem |

A diferença estrutural é que **no caminho evdev não há autorização a perder** —
um `ff_effect` é sempre um pedido de vibração. No caminho DualSense o **mesmo**
report `0x02` carrega lightbar, gatilhos, áudio e microfone, e são os bits de
flag que dizem se os bytes 2 e 3 são vibração ou lixo herdado. Todo defeito de
"chegou zerado" mora aí.

### 6.2 O que o kernel faz — o critério contra o qual comparar

`hid-playstation.c:1323-1332` (tag `v7.0`):

```c
        if (ds->update_rumble) {
            /* Select classic rumble style haptics and enable it. */
            common->valid_flag0 |= DS_OUTPUT_VALID_FLAG0_HAPTICS_SELECT;
            if (ds->use_vibration_v2)
                common->valid_flag2 |= DS_OUTPUT_VALID_FLAG2_COMPATIBLE_VIBRATION2;
            else
                common->valid_flag0 |= DS_OUTPUT_VALID_FLAG0_COMPATIBLE_VIBRATION;
            common->motor_left  = ds->motor_left;
            common->motor_right = ds->motor_right;
            ds->update_rumble = false;
        }
```

Os bits: `COMPATIBLE_VIBRATION` = `BIT(0)` do `valid_flag0`, `HAPTICS_SELECT` =
`BIT(1)` do `valid_flag0`, `COMPATIBLE_VIBRATION2` = `BIT(2)` do `valid_flag2`
(`hid-playstation.c:148-160`). O `valid_flag2` fica no **byte 38** do corpo
comum de 47 (`struct dualsense_output_report_common`, `hid-playstation.c:261`,
com `static_assert(... == 47)` em `:290`).

**E o kernel decide `use_vibration_v2` do mesmo jeito que o SDL** — este
paralelo importa para a seção 6.3:

```c
    if (hdev->product == USB_DEVICE_ID_SONY_PS5_CONTROLLER) {
        /* Feature version 2.21 introduced new vibration method. */
        ds->use_vibration_v2 = ds->update_version >= DS_FEATURE_VERSION(2, 21);
    } else if (hdev->product == USB_DEVICE_ID_SONY_PS5_CONTROLLER_2) {
        ds->use_vibration_v2 = true;
    }
```

`hid-playstation.c:1783-1788`. O `PS5_CONTROLLER_2` é o **Edge**, e para ele o
método v2 é **incondicional**, sem olhar versão — exatamente a mesma forma que o
SDL usa em `SDL_hidapi_ps5.c:443-447`. **Duas engenharias independentes tratam o
Edge como "sempre v2".** É a razão de o PID escolhido pelo vpad mudar o formato
do rumble que ele recebe, e não uma peculiaridade do SDL.

Dois detalhes que valem por si:

- **`update_rumble` é one-shot.** O driver zera a flag depois de emitir. Um
  report seguinte **sem** os bits não repete o pedido — ele simplesmente não
  fala de vibração. Foi isso que produziu, neste projeto, o "tremendo sem parar" e
  o gate correspondente.
- **`HAPTICS_SELECT` mata os haptics de áudio.** Quem o liga troca os motores
  voice-coil de "PCM do jogo" para "rumble emulado". O SDL o liga em todo
  rumble; o kernel também.

**GRAU: ALTA.**

### 6.3 O que o SDL faz — e por que o PID Edge muda o formato

`SDL_hidapi_ps5.c:721-738` (branch `main`):

```c
    if (ctx->vibration_supported) {
        if (ctx->rumble_left || ctx->rumble_right) {
            if (ctx->enhanced_rumble) {
                effects.ucEnableBits3 |= 0x04; // Enable improved rumble emulation on 2.24 firmware and newer
                effects.ucRumbleLeft  = ctx->rumble_left;
                effects.ucRumbleRight = ctx->rumble_right;
            } else {
                effects.ucEnableBits1 |= 0x01; // Enable rumble emulation
                // Shift to reduce effective rumble strength to match Xbox controllers
                effects.ucRumbleLeft  = ctx->rumble_left >> 1;
                effects.ucRumbleRight = ctx->rumble_right >> 1;
            }
            effects.ucEnableBits1 |= 0x02; // Disable audio haptics
        } else {
            // Leaving emulated rumble bits off will restore audio haptics
        }
```

Os nomes do SDL e os do kernel são a mesma coisa com etiquetas diferentes, e a
tabela de tradução é obrigatória para ler as duas fontes juntas
(`DS5EffectsState_t`, `SDL_hidapi_ps5.c:164-187`):

| campo do SDL | offset no corpo | nome no kernel |
|---|---|---|
| `ucEnableBits1` | 0 | `valid_flag0` |
| `ucEnableBits2` | 1 | `valid_flag1` |
| `ucRumbleRight` | 2 | `motor_right` (weak) |
| `ucRumbleLeft` | 3 | `motor_left` (strong) |
| `ucEnableBits3` | **38** | `valid_flag2` |

Agora o ponto: **`enhanced_rumble` é verdadeiro incondicionalmente para o PID do
Edge** (`SDL_hidapi_ps5.c:443-447`), sem consultar a versão de firmware que o
`0ce6` precisa ter. Logo, para o vpad deste projeto o SDL emite **sempre** o
ramo de cima:

- `valid_flag0` = `0x02` (só `HAPTICS_SELECT`), **sem** `COMPATIBLE_VIBRATION`;
- `valid_flag2` = `0x04` (`COMPATIBLE_VIBRATION2`), no byte 38;
- amplitudes **em escala cheia** (o ramo de baixo divide por dois).

E na **parada** (`rumble_left == 0 && rumble_right == 0`) nenhum bit é ligado:
sai um report com flags zeradas e motores zerados. É a causa-raiz do "tremendo
sem parar" já documentada no §8 da canônica do DualSense.

**GRAU: ALTA.**

### 6.4 O sexto suspeito, e ele CAI

A pergunta óbvia depois de 6.3 é: *o vpad descarta o rumble do SDL porque o bit
que ele espera (`0x01`) nunca vem?*

**Não.** O gate deste projeto aceita os **dois** ramos desde 09/08:

```python
    if body[_VALID_FLAG0_OFFSET] & _VIBRATION_FLAGS:      # 0x03 = v1
        return True
    return (
        len(body) > rep.COMMON_VALID_FLAG2
        and bool(body[rep.COMMON_VALID_FLAG2] & rep.VALID_FLAG2_COMPATIBLE_VIBRATION2)
    )
```

`integrations/uhid_gamepad.py:488-517` (`_fala_de_vibracao`). O report do SDL
Edge liga `0x02` no `valid_flag0` — passa pelo **primeiro** teste — e ainda
ligaria `0x04` no `valid_flag2`, que é o segundo. **Passa duas vezes.**

E a parada do SDL tem discriminador próprio, `_e_a_parada_do_sdl`
(`integrations/uhid_gamepad.py:479-485`), que exige `valid_flag0 == 0`,
`valid_flag1 == 0` e motores zerados — exatamente o report que 6.3 descreve.

**Conclusão desta subseção: o formato que o SDL emite para um Edge atravessa o
gate do vpad.** Este suspeito cai por leitura de código, dos dois lados. **GRAU:
ALTA.**

### 6.5 O que a leitura NÃO elimina — as portas que continuam abertas

Escrito como lista de portas, não como hipótese preferida. Nenhuma foi medida.

1. **Ninguém escreve.** O Steam Input, ao adotar o controle, pode simplesmente
   não repassar o force-feedback ao aparelho de origem — o jogo vibra o
   **espelho** `28de:11ff`, que é um evdev com `FF` declarado (o `steamclient.so`
   tem a mensagem `Couldn't configure haptics`, **MEDIDO AQUI**), e o espelho
   não tem para onde mandar. Isto é consistente com o único dado quantitativo
   que existe: 19 escritas em três horas de jogo, ou seja, **silêncio no canal**.
2. **Escreve, e não é o jogo.** O contador do anel não sabe **quem** escreveu, e
   o `hid-playstation` escreve no mesmo canal. A retratação já está registrada
   no `CHANGELOG.md`.
3. **Escreve pelo caminho errado.** Sob Proton, o pedido do jogo Windows pode
   sair pelo `winebus` no `hidraw` do **físico** em vez do vpad — e o físico é
   quem o daemon controla. `PROTON_DISABLE_HIDRAW` existe para fechar essa
   porta, e ele sai sempre que a emulação está ligada com um vpad vivo; só o
   `SDL_GAMECONTROLLER_IGNORE_DEVICES` espera a `cobertura_total` (`daemon/launch_env.py:1608-1620`).
4. **A quantidade de bits de autorização.** Sabe-se que o **conjunto**
   funciona; **nunca** se ensaiou de quantos o firmware precisa, um a um. São
   quatro na mesa: `COMPATIBLE_VIBRATION`, `HAPTICS_SELECT`, `MOTOR_POWER` e
   `COMPATIBLE_VIBRATION2`. O ramo Edge do SDL entrega dois deles; o kernel
   entrega dois; **são conjuntos diferentes**, e ninguém verificou se o aparelho
   aceita o do SDL.
5. **`SDL_HINT_JOYSTICK_ENHANCED_REPORTS`.** O driver PS5 do SDL tem três modos
   (`SDL_hidapi_ps5.c:212-222`): `"0"` nunca usa recursos avançados, `"1"`
   sempre, `"auto"` anuncia mas **não toca no estado do controle até o
   aplicativo pedir explicitamente**. Em `auto`, um jogo que use o gamepad sem
   pedir rumble deixa o caminho inteiro adormecido. Que valor a Steam põe nesse
   hint **não foi medido**.

**O ensaio que separa as cinco** já existe e é o mesmo de sempre: o anel dos
últimos pedidos crus no vpad, com bytes, ramo e idade, durante uma sessão de
jogo real com o Steam Input no caminho. Ele responde, de uma vez: *chegou pedido
e nós descartamos? / era o kernel se passando por jogo? / ninguém escreveu?*
Segue esperando a sessão.

---

## 6-bis. A Steam ESCREVE no controle físico — a lightbar, medida no fio

**Acrescentado em 12/08/2026, e é o achado que fechou dezesseis dias de
investigação da lightbar por Bluetooth.** Esta página descrevia a Steam como
**leitora** que cria espelhos. A Steam também é **escritora**, no `hidraw` de cada
DualSense, e o que a Steam escreve pinta a barra de luz.

Toda esta seção é `MEDIDO AQUI` no ensaio de 11→12/08. O aceite do que a
**barra fez** é o olho de quem confere, com fala literal em cada linha; a **contagem de
pacotes e os `timestamps`** são leitura do instrumento (`btmon`) — e a linha da
rajada de 6-bis.3 é a única do bloco observada por instrumento, e não a olho,
justamente por isso. As linhas de ensaio são
`lightbar-steam-nunca-foi-suspeito`,
`lightbar-probe-limpa`, `lightbar-probe-suja-steam`, `cor-rota-sysfs-com-steam`,
`cor-rota-hidraw-com-steam`, `steam-pinta-e-nao-apaga`, `btmon-probe-suja`,
`btmon-probe-limpa` e
`btmon-a-rajada-tem-hora` em `docs/data/ensaios.csv:41-51`.

### 6-bis.1 A Steam tem o `hidraw` aberto, e com permissão de ESCRITA

Com o daemon **parado**, `readlink` sobre `/proc/*/fd` mostrou o processo
`steam` com quatro `hidraw` abertos, e o `/proc/PID/fdinfo` deu o modo:

| descritor | dispositivo | `flags` em `fdinfo` |
|---|---|---|
| 105 | `/dev/hidraw4` | `02000002` |
| 106 | `/dev/hidraw5` | `02000002` |
| 150 | `/dev/hidraw6` | `02000002` |
| 91 | `/dev/hidraw7` | `02000002` |

Os dois bits baixos de `02000002` são `O_RDWR`. **Não é um leitor curioso: é um
escritor** — e um escritor por controle, não um só.

### 6-bis.2 O que sai no fio: 98 pacotes contra 6

**Instrumento: `btmon`**, duas capturas de 45 s, uma por braço, os mesmos três
controles, a mesma janela. Contagem de pacotes de saída (ACL Data TX do tamanho
de um output report):

| braço | quem tinha o `hidraw` na probe | pacotes de saída | as barras nasceram |
|---|---|---|---|
| sujo | a Steam, viva | **98** | **apagadas** — *"todos ligados e todos apagados"* |
| limpo | ninguém | **6** | **acesas** — *"os 3 ligaram e os três azuis"* |

Os 6 do braço limpo são **dois por controle**: é o que o `hid-playstation`
manda sozinho na probe (o reset de LED e a cor padrão). **Dezesseis vezes menos
escrita, e o resultado inverso.**

**O limite desta medição, dito porque não foi medido:** contaram-se os pacotes,
**não** se decodificou o conteúdo. Não se sabe **que** report a Steam manda, nem
se algum deles pede a barra apagada. As capturas daquela noite não existem
mais (o `/tmp` não passa de um boot); quem continuar grava os dois braços de
novo com `scripts/capturar_a_probe_da_lightbar.sh`, que desde 25/09/2026 lê os
`0x31` na hora e não guarda a captura crua — a captura pode levar a chave de
pareamento.

### 6-bis.3 A escrita é em RAJADA, e a rajada tem hora

A pergunta foi do usuário — *"se medimos quando a steam pinta o lightbar e o player
led então sabemos quando sobrescrever o input da steam não?"* — e os
*timestamps* das mesmas capturas respondem:

| braço | quando os pacotes saíram |
|---|---|
| limpo | os 6, todos nos primeiros **3,9 s**; depois, silêncio |
| sujo | **duas rajadas**: `t+0` a `t+3 s` (58 pacotes) e `t+15` a `t+18 s` (40), com silêncio total entre `t+4` e `t+14` |

As rajadas casam com as probes dos controles, que o usuário acordou um a um. **A Steam
bombardeia durante a probe e depois cala.** Não é disputa permanente: é uma
janela.

**E a rajada não é por controle — é por EVENTO.** Um protótipo que escrevia
1,5 s depois de **cada** conexão nova perdeu dois dos três: só o último ficou
com a cor pedida (só o jogador 4, o controle azul; o resto ficou no padrão da
Steam). **Cada conexão nova faz a Steam repintar todos os controles**, não só
o que chegou.

### 6-bis.4 Em regime a Steam repinta, não apaga

Correção de leitura, e a Steam importa: abrindo a Steam com as três barras **já
acesas** de uma probe limpa, as barras **mudaram para as cores padrão da Steam e
continuaram acesas** — *"fizeram a migração de cores padrão da steam. ainda
ligados"*. A barra estava obedecendo; só que **à Steam**.

**O que a Steam estraga é a PROBE.** Em regime a PROBE é mais um escritor, e perde
para quem escrever depois.

### 6-bis.5 A rota decide quem vence: `hidraw` ganha, `sysfs` perde

Com a Steam **aberta**, viva e pintando as próprias cores, e o daemon parado:

| rota da escrita | o que aconteceu |
|---|---|
| `sysfs` (`multi_intensity` + `brightness`) | **nada** — a barra não mudou. Foi assim a noite inteira |
| `hidraw` cru (report `0x31` montado por `ds_output_report.build_bt_report`, `valid_flag1 = LIGHTBAR_CONTROL_ENABLE`, `common[44..46] = R,G,B`) | **pintou os três** de magenta: *"todos tão magenta"* |

**A consequência para este produto é grande, e é o motivo de esta seção morar
aqui:** por Bluetooth o Hefesto **suprime** a rota `hidraw` de
forma incondicional (em `core/backend_pydualsense.py`),
e por rádio o `sysfs` é a **única** rota que sobra — justamente a que perde para
a Steam.

**E a vitória não encerra a disputa.** O magenta pegou nos três no instante, mas
**não durou nos três**: dois dos controles ficaram magenta, e o branco
vermelho, no jogador 2 — vermelho é a cor de jogador 2 da Steam, ou seja, a Steam
repintou **um** e não os outros dois. **O que decide qual controle a Steam
repinta não foi medido.**

### 6-bis.6 O que isto compra, e a ressalva de produto

O desenho que sai daqui é o que a ressalva formulou — *"não podemos colocar um gatilho
pra sempre que a steam aloprar em sequência algo ativa a sobrescrição
automática?"* — e ele **arma a cada conexão e só dispara quando o rádio
sossega**, escrevendo então em **todos** os controles pela rota `hidraw`. Com a
sequência de conexões encerrada havia cerca de um minuto, uma escrita em cada um
pintou os três, e o aceite de produto veio sem ressalva.

**A ressalva é do usuário, e fica escrita porque é a que impede a reincidência:** esta
é a **segunda** vez que a rota de escrita é apontada como causa neste projeto, não
a primeira. *"Reconectar cura"* já foi concluído e derrubado **quatro vezes
desde 17/07**. Quem for mexer aqui responde antes o que derrubou a conclusão
anterior — senão é o mesmo erro das quatro vezes passadas, com data nova.

**E há uma regra de produto, definida pelo mantenedor, que decide QUANDO esse gatilho pode
agir** (12/08/2026): no Modo Nativo o controle volta para a Steam, e na Conexão
Nativa também; todo o resto é do Hefesto. Em **Conexão Nativa (Sony)** e no
modo em que a entrada é da Steam, o controle é de quem está jogando e o Hefesto
**não** repinta; em todo o resto, quem manda é o Hefesto. É a mesma cerca do
silêncio de saída no modo nativo, agora aplicada à cor.

---

### O QUE FECHOU EM 17/09/2026 — com o FICTICIO03 aberto

Quatro linhas desta tabela morreram numa medição só: `tr '\0' '\n' <
/proc/<pid do jogo>/environ`, com o jogo vivo. É o ensaio que a própria tabela
pedia para as três primeiras, e ele custou trinta segundos.

| # | a pergunta | a resposta MEDIDA |
| --- | --- | --- |
| 1 | a Steam põe `SDL_GAMECONTROLLER_ALLOW_STEAM_VIRTUAL_GAMEPAD=1`? | **SIM** — está no `environ` do processo do jogo |
| 2 | logo, o `0x28de/0x11ff` no `IGNORE_DEVICES` age ou é redundante? | **AGE.** Não é redundante — a variável está em 1, então o par esconde mesmo pelo caminho SDL |
| 6 | em que valor a Steam deixa `SDL_HINT_JOYSTICK_ENHANCED_REPORTS`? | **AUSENTE** do `environ`. A Steam não a escreve; o default da biblioteca é que decide |
| 13 | a queixa do FICTICIO03 se cura com `PROTON_SONY_HIDRAW_XINPUT=1`? | **SIM, e com um preço.** A vibração acorda — 28 pedidos com força, o maior (153,153) de 255, em dois minutos, contra ZERO pedido com força em 35 minutos sem a vibração. **E o giroscópio morre no jogo.** |

**A linha 13 é a que mais ensina, e o preço dessa linha não é trade-off — é defeito
de arranjo.** O vpad continuou publicando movimento o tempo todo durante a
sessão sem giroscópio: `motion_streaming=True` nos dois vpads,
`motion_forwards` acima de 760 mil quadros, os nós `Motion Sensors` do vpad
(`uniq 02:fe:…`) vivos desde 14:28. Quem parou de entregar movimento ao jogo
foi o winebus, não o produto.

**E a hipótese concorrente foi medida e CAIU.** O `ALLOW_STEAM_VIRTUAL_GAMEPAD=1`
da linha 1 levantava a suspeita de que a Steam Input tivesse entrado no meio e
a variável fosse coincidência. Quatro provas de disco dizem que não: o evento
`ponte_confirmada` do produto grava `steam_input=False` para o appid 3357650, o
jogo não está na allowlist de Steam Input do projeto, não há `controller_configs`
para ele, e nenhum vpad foi suspenso por Steam Input no dia.

**O que isso deixa em aberto, e é a pergunta que substitui as quatro:** o
`PROTON_SONY_HIDRAW_XINPUT` **converte** o device em XInput em vez de
**acrescentar** um. O jogo usa os DOIS canais — lê entrada pelo HID PS5 e pede
rumble por XInput —, então existe um estado em que os dois coexistem. Como
pedi-lo é o que falta medir.

## 6-ter. O pedido de feature de 128 bytes — o GET_REPORT do pad USB virtual (14/10/2026)

**MEDIDO AQUI** em 14/10/2026, com o Ficticio07 no GE-Proton11-7 e 4 pads virtuais
no gadget USB (o `hefesto-pad-*` do broker). Sonda: `bpftrace` nas chamadas lentas
do `winedevice`. Prova direta: `HIDIOCGFEATURE` por Python no hidraw de cada pad.

- **O pedido é de 128 bytes.** O `winedevice` faz `ioctl(HIDIOCGFEATURE(128))` em
  cada hidraw de pad, e o SDL HIDAPI usa o mesmo buffer de 128 bytes. O hidraw
  passa esse tamanho ao `wLength` do GET_REPORT. Nenhum dos dois pede o tamanho
  do relatório.
- **O físico responde curto e fecha.** No cabo, o DualSense responde a 0x05 com
  41 bytes em ~200 ms e a 0x09 com 20 bytes. O pacote curto encerra a
  transferência. Só a 0x20, de 64 bytes, pendura (`-110` aos ~5,7 s): 64 bytes
  enchem o pacote do ep0 e não vem o pacote vazio.
- **O pad virtual pendurava em TODA feature.** O `usb_f_hid` de fábrica (v7.1.5 e
  o master de 14/10) responde com `min(wLength, report_length, 64)` e
  `req->zero = 0`. Ele ignora o `length` que o Hefesto grava pelo
  `GADGET_HID_WRITE_GET_REPORT`
  (`pacote_do_get_report` em `src/hefesto_dualsense4unix/integrations/pad_usb.py:307`). Toda resposta sai com 64 bytes, sem o pacote vazio, e
  todo pedido de 128 volta `-110` aos ~5,1 s. Com 4 pads e várias features por
  pad, o `winebus` estoura o prazo de 10 s do `services.exe` (`1053`) e o jogo sobe
  sem controle nenhum.
- **A cura** é o `usb_f_hid` da casa (`assets/dkms/usb-f-hid/`). A resposta fecha
  no tamanho gravado, e o pacote vazio vai quando a resposta é menor que o
  `wLength` (`f_hidg_size_get_report` em `assets/dkms/usb-f-hid/f_hid.c:591`).
  Medido com ele: 41, 20 e 64 bytes em 2 a 6 ms nos 4 pads, nenhum `1053`.
  As marcas dele são os parâmetros `get_report_sized` (patch `0001`) e
  `get_report_refuses` (patch `0002`) em `/sys/module/usb_f_hid/parameters/`.
  Só o módulo com todas conta como curado: a lista tem dono no
  `DKMS_MARCAS_DO_USB_F_HID` de `scripts/dkms_lib.sh` e no `MARCAS_DO_F_HID` de
  `pad_usb.py`, e o `doctor` dá `[FAIL]` nomeando a que falta.

## 7. O que continua em aberto por falta de medição

Uma variável por linha, que é como se ataca isto.

| # | pergunta | o ensaio que a fecha | seção |
|---|---|---|---|
| 3 | a taxa real do giroscópio do vpad Edge — 250 ou 1000 para o jogo? | os quatro passos de 5.3, **contra a SDL3 da Steam** | 5 |
| 4 | de quantos bits de autorização o firmware precisa para vibrar? | ensaio no aparelho, um bit por vez, com o controle na mão do usuário | 6.5 |
| 5 | o pedido de rumble do jogo chega ao vpad numa sessão com Steam Input? | o anel de pedidos crus, sessão de jogo real | 6.5 |
| 7 | **que report** a Steam manda nos 98 pacotes da rajada, e algum deles pede a barra apagada? | regravar os dois braços com `scripts/capturar_a_probe_da_lightbar.sh` e comparar os `0x31` distintos que ele imprime — o parser de 12/08 (um `awk` sobre o `btmon -r`) não venceu o formato, e desde 25/09 a leitura é a do `btsnoop` binário | 6-bis.2 |
| 8 | **o que decide qual controle** a Steam repinta depois de perder a cor? | repetir a escrita por `hidraw` nos três e observar qual volta ao padrão de produto | 6-bis.5 |
| 9 | a **volta** do ensaio da lightbar: subir os controles com a Steam viva na probe, **de propósito**, e ver o defeito voltar | o mesmo desenho de 6-bis.2, com o braço sujo provocado | 6-bis |
| 11 | o que a **classe própria do Edge** muda no motor do jogo — o consumidor do `ebx` da cadeia de `cmp` | desmontar o ramo, ou abrir o jogo com `PROTON_LOG=+hid` | 5-ter.4 |
| 12 | o `winebus` enumera os nós **evdev** do físico quando o `hidraw` dele está negado/inacessível? | `PROTON_LOG=+hid` com o jogo aberto, contando `udev_add_device` por nó | 5-ter.9 |
| 10 | o giroscópio do vpad **no jogo**, com a biblioteca que o jogo carrega: HIDAPI ligado no sdl2-compat (no SDL3, a 5-bis.6), o contêiner do sniper por dentro, o vpad que nasce com o jogo aberto na 2.32.10, e qual SDL cada jogo carrega (`/proc/<pid>/maps`) | o ensaio com os quatro controles, com o jogo aberto | 5-bis |

Os itens 1, 2 e 6 saem **do mesmo comando**, custam trinta segundos e fecham
três linhas de uma vez. É o melhor negócio desta tabela.

**O item 9 é o que falta para o suspeito fechar, e ele não é formalidade.** O
método do Hefesto pede ida **e** volta: tirar o suspeito e ver curar, devolver e
ver o defeito voltar. A ida está feita (sem a Steam → três de três obedeceram);
a volta **estava em curso quando dois controles caíram sozinhos do rádio** e o
ensaio acabou ali. Enquanto a volta não existir, o caderno
(`scripts/eliminacao.py`) devolve **CONFUSO** para este suspeito, e está certo
em devolver.

---

## 8. Fontes

**Código lido nesta sessão** (a tag ou branch está em 0.2)

- `xpad.c` — `https://github.com/torvalds/linux/blob/v7.0/drivers/input/joystick/xpad.c`
- `hid-playstation.c` — `https://github.com/torvalds/linux/blob/v7.0/drivers/hid/hid-playstation.c`
- `SDL_hidapi_ps5.c` — `https://github.com/libsdl-org/SDL/blob/main/src/joystick/hidapi/SDL_hidapi_ps5.c`
- `SDL_gamepad.c` — `https://github.com/libsdl-org/SDL/blob/main/src/joystick/SDL_gamepad.c`
- `SDL_joystick.c` — `https://github.com/libsdl-org/SDL/blob/main/src/joystick/SDL_joystick.c`
- `SDL_sysjoystick.c` (Linux) — `https://github.com/libsdl-org/SDL/blob/main/src/joystick/linux/SDL_sysjoystick.c`
- `SDL_hidapijoystick.c` — `https://github.com/libsdl-org/SDL/blob/main/src/joystick/hidapi/SDL_hidapijoystick.c`
- `SDL_steam_virtual_gamepad.c` — `https://github.com/libsdl-org/SDL/blob/main/src/joystick/SDL_steam_virtual_gamepad.c`
- `usb_ids.h`, `controller_list.h` — mesmo diretório `src/joystick/` do SDL
- `SDL_gamecontroller.c` (SDL2) — `https://github.com/libsdl-org/SDL/blob/SDL2/src/joystick/SDL_gamecontroller.c`
- `hidapi/linux/hid.c`, `joystick/linux/SDL_sysjoystick.c`, `core/linux/SDL_udev.c`,
  `joystick/SDL_gamecontroller.c`, `joystick/hidapi/SDL_hidapijoystick.c` e
  `include/SDL_hidapi.h` (SDL2, seção 5-bis) — `https://github.com/libsdl-org/SDL/tree/release-2.30.0`,
  e as mesmas nas tags `release-2.30.12` e `release-2.32.10`
- `hidapi/linux/hid.c` e `include/SDL3/SDL_hidapi.h` (SDL3, seção 5-bis) — `https://github.com/libsdl-org/SDL/tree/release-3.4.0`
- `winebus.sys` — `https://github.com/ValveSoftware/wine/blob/proton_10.0/dlls/winebus.sys/main.c`
  e `.../dlls/winebus.sys/unixlib.h`

**Documentação de comunidade**

- free60, o layout do pacote do Xbox 360 — citada pelo próprio comentário do
  `xpad`, `http://www.free60.org/wiki/Gamepad`
- Proton, DualSense advanced features — `https://github.com/ValveSoftware/Proton/issues/5900`

**Binários desta máquina** (leitura por `strings(1)`, 11/08/2026)

- `~/.steam/debian-installation/ubuntu12_32/steamclient.so`
- `~/.steam/debian-installation/steamrt64/libSDL3.so.0`
- as libSDL dos runtimes da Steam medidas na seção 5-bis, e o
  `changelog.Debian.gz` do pacote `libsdl2-2.0-0` da Ubuntu (13/09/2026)
- `Proton 10.0/files/lib/wine/x86_64-windows/winebus.sys` e o script `proton`
  dos Protons 10.0 e 11.0

**Nesta árvore**

- [a canônica do DualSense](dualsense-referencia-canonica.md) — o aparelho, os
  47 bytes, o §8 do rumble preso
- [a canônica dos externos](externos-referencia-canonica.md) — Pro e 8BitDo, e o
  irmão medido da divergência de taxas
- [paridade Bluetooth × cabo](paridade-bluetooth-versus-cabo.md) — o transporte
- [METODO-DE-ISOLAMENTO](../method/METODO-DE-ISOLAMENTO.md) — como se ensaia um
  bit de cada vez
