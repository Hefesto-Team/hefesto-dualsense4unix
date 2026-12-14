# DualSense — a referência canônica do protocolo

Os ensaios citados aqui (`docs/data/ensaios.csv`, `scripts/ensaios/` e afins) ficaram no commit
[`c0d5ee7b0f`](https://github.com/Hefesto-Team/hefesto-dualsense4unix/tree/c0d5ee7b0f).

**A fonte única de verdade deste projeto sobre o que o controle entende.**

- **Levantado em:** 01/08/2026, por duas frentes de pesquisa, e conferido contra
  o código desta árvore
- **Por que este arquivo existe:** o pedido foi guardar a
  pesquisa dos agentes de forma permanente no projeto, como
  documentação física, e atualizar as demais páginas principais para que essa
  lacuna de conhecimento não se repita no repositório.
- **Regra de uso:** quando este documento e outro discordarem, **este vence** —
  mas só nas linhas marcadas ALTA. Ver "Como ler os graus de confiança"

## Como ler os graus de confiança

Toda linha técnica aqui carrega um grau, e ele não é decorativo. Este projeto já
tomou decisão errada por confundir "documentação de comunidade" com "fato".

| grau | significa | exemplo |
|---|---|---|
| **ALTA** | está no kernel mainline, ou na enum da própria Sony, ou em ≥2 engenharias reversas independentes que concordam | o mapa dos 47 bytes do report de saída |
| **MÉDIA** | uma fonte de comunidade respeitada, sem contradição conhecida | o byte de volume do fone |
| **BAIXA** | inferência ou fonte única | os modos de gatilho "não oficiais" |
| **MEDIDO AQUI** | conferido nesta máquina, nesta árvore | a curva do volume do alto-falante |
| **FONTE DESTA MÁQUINA** | lido no fonte que compilou o módulo carregado agora, com `caminho:linha` | o padrão de player LED do jogador 4 |
| **LIDO NO DESCRITOR** | o que o `report_descriptor` **daquela unidade, naquele transporte** declara. É dado do aparelho, e **não** é o que o firmware faz com ele | os nove reports de saída que o rádio declara |
| **HIPÓTESE** | não medido, e marcado assim para que ninguém o cite como fato. Uma hipótese forte continua sendo hipótese | que os bytes além do `common` sejam áudio |

**Três apelidos, acrescentados em 15/08/2026, e nenhum deles é grau novo** —
são os mesmos graus ditos com o instrumento no nome, e é assim que a seção da
escada `0x31`-`0x39` os escreve:

| apelido | é o mesmo que |
|---|---|
| **MEDIDO NO APARELHO** | **MEDIDO AQUI** — o que o usuário viu no plástico, ou o que o `btmon` capturou no fio |
| **LIDO NO FONTE** | **FONTE DESTA MÁQUINA** quando a fonte é o driver desta árvore; **ALTA** quando é o header da Sony |

E a regra que a origina: **medir contra a ferramenta errada produz um resultado
convincente e falso.** Em 01/08 mediu-se o gamepad virtual contra a `libSDL2`
do Ubuntu e concluiu-se que ele não entregava nada; a biblioteca que os jogos
usam entrega tudo. Todo instrumento tem de declarar contra o que mediu.

**O critério de fonte, fixado em 11/08/2026 — toda citação diz contra QUE fonte
foi feita.** São duas metades:

1. **Fonte externa se cita por tag ou commit, nunca por ramo.** `master` e
   `main` andam sozinhos, e uma citação de linha contra eles apodrece sem
   ninguém notar. Toda URL desta página está fixada.
2. **Afirmação sobre *"o kernel"* diz QUAL kernel.** O que roda aqui é
   `7.0.11-76070011-generic`, e o `hid-playstation` dele **não é o vanilla**: é
   o DKMS desta árvore (`assets/dkms/hid-playstation/`), que é o `v7.0.11` do
   Pop!_OS mais os dois patches do Hefesto — proveniência e `sha256` conferidos
   em `assets/dkms/hid-playstation/patch/BASELINE`. É esse arquivo que as
   linhas **FONTE DESTA MÁQUINA** citam.

**Consequência de grau, e a regra derruba linhas que já estiveram escritas aqui:**
grau herdado de *"o kernel tal faz assim"*, sem o fonte na mão, **não é ALTA**.
Ou se abre o arquivo e se cita a linha — e aí é FONTE DESTA MÁQUINA — ou o grau
desce.

## O que caducou em 11/08/2026 — leia antes de citar esta página

Oito afirmações daqui foram confrontadas **linha a linha contra o código desta
árvore** em 11/08/2026, a partir das ressalvas do mapa de canais
(`docs/data/mapa-controles.csv`). Este índice é só o atalho.

**E a segunda passagem do mesmo dia mudou o que se faz com o que caduca**, por
decisão de produto: **fato errado se substitui, decisão medida se data.** Número
errado não guarda decisão nenhuma — mantê-lo ao lado do certo só obriga a
próxima pessoa a escolher entre duas afirmações, e a próxima pessoa pode escolher errado. O
que ganha nota datada é o que, se sumisse, faria alguém repetir trabalho ou
pagar um custo já pago.

| onde | o que a página dizia | o que vale em 11/08 |
|---|---|---|
| §2 | `common[4..7]` é PROVÁVEL; o kernel os chama `reserved[4]` | **CADUCOU** — ALTA nos bytes 5, 6 e 7. O byte 4 se parte em dois: campo ALTA, **bit** de autorização MÉDIA |
| §3 | *"Este projeto escreve só o volume"* | **CADUCOU** — o pré-amp e a rota são escritos desde 01-02/08 |
| §3 | o áudio por Bluetooth sai no report `0x32` | **RESPONDIDO EM 10/09/2026: é o `0x35`, de 334 B** — um quadro Opus de 10 ms por report, a cada 10,667 ms, escrito no `/dev/hidraw` com o daemon vivo. Foram 70 s de áudio ouvido, sem corte. Nem `0x32` nem `0x39`: os dois aceitam o `common` e nenhum toca som — é a **falácia do canal que responde**. Ver *"O som que saiu pelo rádio"* |
| §4 | a decodificação dos modos está curada | `weapon()` e `vibration()` seguem mandando o modo ERRADO pelo critério desta própria seção — **não medido** |
| §5 | player LED do jogador 4 | **CORRIGIDO** — é `xx-xx`, pelo fonte do driver instalado na máquina de teste. O padrão que estava escrito aqui é o de *slot fora da tabela* do código do Hefesto |
| §5 | a taxa do giroscópio, *"nunca medida"* | **MEDIDA em 11/08** — cabo 250,0 Hz exatos, rádio variável em rajadas. O que continua aberto é o que o **SDL declara ao jogo**, não o que o aparelho entrega |
| §6 | *"o gamepad virtual nunca escreve o byte 53"* | **CADUCOU** — escreve desde 09/08, e a conclusão que se tirava dali estava **invertida** |
| §6 | byte 52 = `ucBatteryLevel` | **INCOMPLETO** — o nibble ALTO é estado de carga, e o código o decodifica em cinco casos |

**E uma nona, medida no ensaio de 11→12/08/2026, que é a mais cara das nove:**
a coluna *"validado por"* da tabela do §2 descreve o que o report **declara**,
não o que o firmware **exige**. Para os dois bytes de motor os dois divergem —
o aparelho obedeceu a `common[2]`/`common[3]` **com os bits de vibração
desligados**, e essa diferença derrubou a premissa de uma cura inteira que já
estava escrita nesta árvore. A medição, com a fala do usuário e a ressalva de escopo,
está no §2, em *"Os BITS de vibração não são porteiro dos BYTES de motor"*.

**E uma décima, de 15/08/2026, que é de escopo e não de byte:** esta página
descrevia **três** feature reports, e o descritor **do rádio** declara
**dezessete**. Os dezessete foram lidos nos quatro DualSense do usuário, por rádio, e
o resultado está em *"Os feature reports — o censo dos dezessete"*, mais abaixo.
Duas coisas saem de lá e valem para quem for medir qualquer feature: **por rádio
se repete a leitura** — o retry é **seguro de vida, não pedágio** (o timeout de
3 s do BlueZ custa 3,2-3,7 s **quando bate**, e naquela manhã um dos quatro só
respondeu na quinta tentativa; o regime normal é outro, e está medido) — e **se
valida `buf[0] == report_id`** (um dos quatro devolveu `0x80` no lugar do `0x20`
pedido).

> **SUBSTITUIÇÃO DE FATO — 15/08/2026, 19h, pela troca de braços.** Esta entrada
> dizia, sem a ressalva do *"quando bate"*, que ler feature por rádio custava
> 3,2-3,7 s. **O braço caro é o CABO, e por um fator de vinte:** com os mesmos
> quatro aparelhos passando pelos dois transportes, 78 leituras deram **0,21 s
> por leitura no cabo** (`min = max = 0,21` em 44 leituras de cabo, cara de
> temporizador) contra **0,01-0,02 s no rádio**. Nenhum retry em 102 leituras
> somando as duas corridas da tarde. A medição, a ressalva e a explicação de como
> a crença nasceu estão em
> A TROCA DE BRAÇOS.
> E o número **dezessete** é do descritor do **rádio**: o do cabo declara
> **vinte e dois**, a união é **vinte e quatro**, e nenhum conjunto é
> subconjunto do outro.

**E uma décima primeira, da mesma madrugada de 15/08/2026, que é a de maior
alcance:** esta página descrevia o report de saída como se houvesse **um**, o
`0x02`. Isso vale **só para o cabo**. Por rádio o aparelho declara **nove**
reports de saída — `0x31` a `0x39`, em escada de +64 bytes até 525 — e o
firmware **executa** o `common` de 47 bytes em pelo menos três deles, medido com
a lightbar e o olho de quem confere. A seção *"Os reports de saída por transporte — a
escada `0x31`-`0x39` do rádio"*, logo depois do §2, traz a tabela, o método e o
envelope. **O que a tabela NÃO diz** — e a distinção é o ponto — é o que os bytes
além do `common` carregam: isso continua **não identificado**.

**Documento irmão:**
[os externos — Pro Controller e 8BitDo](externos-referencia-canonica.md). Esta
página vale **só para o DualSense**. Os controles das outras linhagens têm
envelope, escalas de IMU, escala de bateria e limitador de taxa **diferentes** —
e um instrumento escrito para um deles escreve lixo no outro.

---

## 1. De onde vem a documentação da Sony

**O SDK do PS5 (`libpad` / `ScePad`) é fechado, sob NDA.** O acesso passa por
PlayStation Partners → GDPA → DevNet. Nada dele é público, e não adianta
procurar.

**Duas partes escaparam por vias legítimas, e são o alicerce deste documento:**

### 1.1. O header da Sony dentro do Steamworks SDK — ALTA

A Valve redistribui, no Steamworks SDK ≥ 1.55, o arquivo
`public/steam/isteamdualsense.h`, que traz o header da Sony **verbatim**, com o
cabeçalho `Copyright (C) 2019 Sony Interactive Entertainment Inc.`

Ele define a enum oficial dos modos de gatilho e as faixas de cada parâmetro:

```c
typedef enum ScePadTriggerEffectMode {
  SCE_PAD_TRIGGER_EFFECT_MODE_OFF,
  SCE_PAD_TRIGGER_EFFECT_MODE_FEEDBACK,
  SCE_PAD_TRIGGER_EFFECT_MODE_WEAPON,
  SCE_PAD_TRIGGER_EFFECT_MODE_VIBRATION,
  SCE_PAD_TRIGGER_EFFECT_MODE_MULTIPLE_POSITION_FEEDBACK,
  SCE_PAD_TRIGGER_EFFECT_MODE_SLOPE_FEEDBACK,
  SCE_PAD_TRIGGER_EFFECT_MODE_MULTIPLE_POSITION_VIBRATION,
} ScePadTriggerEffectMode;

FeedbackParam { position(0~9); strength(0~8); }
WeaponParam   { startPosition(2~7); endPosition; strength(0~8); }
VibrationParam{ position(0~9); amplitude(0~8); frequency(0~255 Hz); }
MultiplePositionFeedbackParam  { strength[10] (0~8); }
SlopeFeedbackParam { startPosition; endPosition; startStrength(1~8); endStrength(1~8); }
MultiplePositionVibrationParam { frequency(0~255); amplitude[10] (0~8); }
```

ATENÇÃO: **Ressalva jurídica, e a ressalva é séria:** o texto é da Sony e está marcado
*"SIE CONFIDENTIAL"*. Use como referência de **semântica e faixas**, cite a
URL — **nunca copie o header para dentro deste repositório.**

Fonte, fixada no commit (o repositório não publica tag, e o ramo padrão anda):
`https://github.com/rlabrecque/SteamworksSDK/blob/df2baabf574a738ef1ea90a7e89339107fc0a279/public/steam/isteamdualsense.h`

### 1.2. O driver `hid-playstation` — escrito por um funcionário da Sony — ALTA

O driver do kernel Linux foi escrito por **Roderick Colenbrander, da Sony
Interactive Entertainment**. É a fonte mais próxima de oficial em aberto, e ele
explicou as decisões por escrito na lista `linux-input`.

**O que ele implementa:** botões e eixos, bateria, IMU com calibração, touchpad,
lightbar, player LEDs, rumble clássico, mute do microfone, CRC-32 do Bluetooth,
firmware info, pareamento.

**O que ele deixou de fora, DE PROPÓSITO** — e esta frase é a razão de este
projeto poder existir:

> *"the DualSense features a haptics system based on voicecoil motors, which
> requires PCM data (or special HID packets using Bluetooth). There is no
> appropriate API yet in the Linux kernel to expose these."*

E sobre os gatilhos adaptativos: ficaram de fora para *"have a dialog on how to
expose these over time in a generic way"*.

**Consequência prática:** o espaço de usuário é o dono desses bytes **por
omissão declarada do driver**, não por acidente. É por isso que eles chegam
intactos ao `hidraw`.

Fontes: `https://yhbt.net/lore/all/20210117230956.173031-3-roderick@gaikai.com/T/`
· mainline fixado na tag,
`https://github.com/torvalds/linux/blob/v7.0/drivers/hid/hid-playstation.c`
· **e o fonte que roda aqui**, que é o que esta página cita por linha:
`assets/dkms/hid-playstation/hid-playstation.c` — `v7.0.11` do Pop!_OS
(`raw.githubusercontent.com/pop-os/linux/3af2f9de43174ce5063110f94b7b01226499ba13/drivers/hid/hid-playstation.c`)
mais os dois patches do Hefesto

### 1.3. O que a Sony publicou para PC — nada de técnico

O app **PlayStation Accessories** (Windows) atualiza firmware e customiza o
Edge. **Não há SDK, API nem nota técnica.** Tudo que funciona em PC é o jogo
falando HID cru.

---

## 2. O report de saída `0x02` — os 47 bytes do `common`

**Grau: FONTE DESTA MÁQUINA** — a `struct dualsense_output_report_common` do
driver que roda aqui (`assets/dkms/hid-playstation/hid-playstation.c:341-369`,
com o `static_assert` de 47 bytes em `:349`) e o `dualsensectl` são idênticos
campo a campo.

| off | campo | faixa | validado por |
|---|---|---|---|
| 0, 1 | `valid_flag0`, `valid_flag1` | — | — |
| 2, 3 | `motor_right`, `motor_left` | 0-255 | flag0 bit0/bit1 |
| 4 | `headphone_volume` | **0x00–0x7F** | flag0 bit4 *(MÉDIA)* |
| 5 | `speaker_volume` | 0x00–0xFF | flag0 bit5 |
| 6 | `mic_volume` | **0x00–0x40** | flag0 bit6 |
| 7 | `audio_control` | ver §3 | flag0 bit7 |
| 8 | `mute_button_led` | **0–3, e SÓ** (ver §8.1) | flag1 bit0 |
| 9 | `power_save_control` | bit4 = mic mute | flag1 bit1 |
| 10 | `right_trigger_motor_mode` | ver §4 | flag0 0x04 |
| 11–20 | `right_trigger_param[10]` | — | idem |
| 21 | `left_trigger_motor_mode` | — | flag0 0x08 |
| 22–31 | `left_trigger_param[10]` | — | idem |
| 32–35 | `host_timestamp` (u32) | sincronismo de haptics | — |
| 36 | `reduce_motor_power` | — | flag1 bit6 |
| 37 | `audio_control2` | bits0-2 **pré-amp**; bit4 beam forming | **flag1 bit7** |
| 38 | `valid_flag2` | bit1 lightbar setup, bit2 vibration v2 | — |
| 39 | `haptics_flags` | bit0 filtro passa-baixa | — |
| 41 | `lightbar_setup` | **bit1 = fade out** | flag2 bit1 |
| 42 | `led_brightness` | 0-2 | flag2 bit0 |
| 43 | `player_leds` | `& 0x1F`; 0x20 = sem fade | flag1 bit4 |
| 44–46 | lightbar R, G, B | — | flag1 bit2 |

### §8.1 — `mute_button_led` é um ENUM DE QUATRO ESTADOS, não um brilho

**Medido no aparelho em 02/09/2026, com o olho de quem confere, NOS DOIS TRANSPORTES.** Esta coluna
esteve em branco desde que a tabela existe: ninguém neste projeto jamais tinha
escrito neste byte nada além de 0 e 1, porque o driver só escreve
`ds->mic_muted`, que é `bool` (`hid-playstation.c:1540`).

| valor | a luz do botão do microfone |
| --- | --- |
| `0` | apagada |
| `1` | acesa, fixa |
| `2` | **piscando** |
| `3` | **piscando, mais lento que o `2`** |
| `4` | apagada |
| `64` | apagada |
| `255` | apagada |

**A faixa válida é `0..3`, e o `4` já está fora.** O `255` é o que decide a
forma: `255 & 0x03 = 3`, que deveria piscar lento — e apaga. Logo o firmware
**valida a faixa**, não mascara bits. Um campo que mascarasse teria acendido.

**Não existe controle de brilho por este byte** — era a hipótese que motivou a
medição, e a medição caiu. Mas o PWM EXISTE no aparelho: o pisca rampa em vez de
ligar e desligar seco (observado ao vivo). O brilho intermediário é
fisicamente possível; o que não se sabe é se algum campo o expõe. **Isso é
pergunta em aberto, não fato.**

Em aberto também: repetido o `2` depois de outros valores, ele volta a piscar —
mas não se conseguiu cravar se a CADÊNCIA é a mesma. Resolver pede instrumento
(câmera lenta ou medição de período), não olho.

**O RÁDIO É O MESMO CANAL, e isto foi medido, não deduzido.** Os quatro
estados saem idênticos por Bluetooth (`docs/data/ensaios.csv`:
`led-mic-nivel-radio-1`). O envelope muda — report e CRC do rádio —, o campo
não. A suspeita contrária era razoável e caiu: a lightbar por rádio é ignorada
por alguns controles usados nos ensaios, e o mapa registra isso desde 15/08/2026.

Como se mede de novo: `scripts/ensaios/nivel_do_led_do_mic.py`. Ele fala pelo
daemon vivo (`mic.led.set`), porque escrita crua no hidraw é sobrescrita pelo
report seguinte — e devolve a posse no `finally`, sem o quê o botão físico
para de mandar na luz.

**Nota de proveniência que muda o que estava escrito nesta árvore:** o
`core/ds_output_report.py` marcava `common[4..7]` como *"PROVÁVEL, não medido"*,
porque o kernel os declarava `reserved`. **Isso caducou**, e a fonte que o
derruba está no disco: o driver desta máquina **nomeia esses campos exatamente
assim** — `headphone_volume`, `speaker_volume`, `mic_volume` e `audio_control`
em `assets/dkms/hid-playstation/hid-playstation.c:350-353`, com os tetos `0x7f`
e `0x40` escritos no próprio comentário do fonte. (A origem upstream é a série
do jack de áudio da Collabora, que entrou no 6.18; o que se cita aqui por linha
é o fonte compilado nesta máquina, não o 6.18.) Os bytes 5, 6 e 7 podem ser
promovidos a ALTA; o byte 4 (fone) segue MÉDIA.

> **NOTA DATADA — 11/08/2026: o código não tinha acompanhado, e ele se
> contradizia sozinho.**
>
> A nota acima é de 01/08 e diz *"podem ser promovidos"*. Dez dias depois o
> comentário do `core/ds_output_report.py` **ainda** afirmava que o kernel
> declara `common[4..7]` como `reserved[4]`, que nunca os escreve, e que o
> mapeamento é PROVÁVEL — enquanto **o mesmo arquivo**, umas dezenas de linhas
> abaixo, atribuía "ao kernel 6.18", sem dizer contra que fonte, os tetos
> `0x7F` (fone) e `0x40` (microfone). Um comentário negava a fonte que o outro
> citava, e nenhum dos dois apontava para um arquivo que alguém pudesse abrir.
>
> **Curado hoje**, sem tocar em lógica: `core/ds_output_report.py:57-57`. O
> texto de 01/08 ficou visível ali dentro, riscado por nota, não por deleção.
>
> **O grau, agora explícito** — e ele se parte em dois no byte 4, que é o
> ponto que se perdia quando a linha dizia só *"MÉDIA"*:
>
> | | o CAMPO | o BIT que o autoriza |
> |---|---|---|
> | `common[5]` alto-falante | **ALTA** — `hid-playstation.c:330` | **ALTA** — `SPEAKER_VOLUME_ENABLE`, `:209` |
> | `common[6]` microfone | **ALTA** — `:331`, com o teto `0x40` no comentário do fonte | **ALTA** — `MIC_VOLUME_ENABLE`, `:210` |
> | `common[7]` caminho de áudio | **ALTA** — `:332` | **ALTA** — `AUDIO_CONTROL_ENABLE`, `:211` |
> | `common[4]` fone | **ALTA** — `:329`, com o teto `0x7f` no comentário do fonte | **MÉDIA** — o driver define enable para os outros três e **nenhum** para o fone; o `0x10` desta árvore é de comunidade, e **ninguém mediu o que ele faz** |
>
> **A fonte, agora com endereço:** o `hid-playstation` **foi relido em 11/08**,
> e o que se releu é o desta máquina —
> `assets/dkms/hid-playstation/hid-playstation.c`, o fonte que compilou o
> módulo carregado agora. As linhas da tabela acima saem dele. A leitura
> completa, seção a seção, está em
> [o driver `hid-playstation` por dentro](driver-hid-playstation.md).
>
> **O que a releitura NÃO fecha:** o bit `0x10`. Ele não existe no driver em
> forma nenhuma, então nenhuma leitura de fonte pode promovê-lo — quem quiser
> grau MEDIDO AQUI para ele precisa do ensaio da lista final desta página, com
> headset no jack.

### Os BITS de vibração não são porteiro dos BYTES de motor

**Grau: MEDIDO AQUI**, no ensaio de 11→12/08/2026, com o olho de quem confere como
aceite. Ensaio `keepalive-premissa-troca-de-lado`
(`docs/data/ensaios.csv:24`), instrumento
`scripts/ensaio_o_keepalive_mata_o_rumble.py`, report montado pelo
`_build_common` do próprio produto.

A tabela acima diz que `motor_right`/`motor_left` são *"validados por flag0
bit0/bit1"*. Isso descreve o que o report **declara** — e este projeto leu ali,
por meses, uma promessa que o firmware não faz: a de que **sem os bits o
aparelho ignora os bytes**.

**O ensaio, desenhado para não pedir cronômetro à mão do usuário.** Com o daemon
parado, um `EV_FF` pelo evdev ligou o motor **esquerdo**. Em seguida saiu **um
único** report com os bits de vibração **desligados** (`flag0` `0x01|0x02`, a
atenuação `0x40` do `flag1` e o `0x04` do `flag2`) pedindo `common[2] = 200`
(direito) e `common[3] = 0` (esquerdo). Resultado: o tremor começou à esquerda,
passou para a direita e lá morreu.

**O tremor trocou de lado.** Logo o report agiu, e agiu **pelos bytes**. O lado
que estava parado começou a vibrar e o que estava vibrando parou, sem que
nenhum bit de autorização estivesse ligado naquele report.

**A dose-resposta que fechou a conta pelo outro lado** (ensaios
`keepalive-dose-cabo` e `keepalive-dose-radio`, `docs/data/ensaios.csv:22-23`):
subindo a constante de keepalive do produto de **0,5 s para 8,0 s**, a vibração
de terceiros passou a durar **oito segundos exatos** nos dois transportes.
Resultado: os dois vibraram por 8 segundos. A duração seguiu o valor da
constante — isso é relação causal, não vizinhança.

**O escopo, dito com todas as letras, porque a generalização aqui é tentadora:**

- **o que está medido** é que, com a vibração **já autorizada por um report
  anterior de outro escritor** (o driver do kernel, no caminho do `EV_FF`), os
  reports seguintes agem sobre `common[2]`/`common[3]` **independentemente dos
  próprios bits**;
- **o que NÃO está medido** é o aparelho recém-ligado: se um report com os bits
  nunca ligados desde o *power-on* põe um motor para girar do silêncio, ninguém
  aqui viu;
- **o que NÃO está medido para nenhum outro bloco.** Os blocos de gatilho
  (`common[10..20]` e `common[21..31]`), os de LED e os de áudio também saem em
  **todo** report, fora de qualquer condicional. A previsão de que se
  comportassem como os motores foi **medida para o gatilho e caiu** (ver §4, e
  `docs/data/ensaios.csv:29-30,37`); para LED e áudio continua sem ensaio.

**A consequência para quem escreve neste aparelho**, e é a razão de esta
subseção existir: **não há valor neutro para `common[2]`/`common[3]`**. O
report é atômico, os dois bytes viajam em todo write, e o aparelho não devolve
o que o outro escritor pediu — então "carregar o último valor conhecido" seria
carregar o **nosso** zero com outro nome. Quem quiser preservar a vibração de
outro dono só tem uma saída: **o write que não acontece**. Foi essa a cura
aplicada aqui (em
`core/backend_pydualsense.py`: o keepalive deixou de ser perpétuo e passou a
valer só na janela de confirmação depois de cada mudança real).

---

## Os reports de saída por transporte — a escada `0x31`-`0x39` do rádio

Até 14/08/2026 esta página tratava *"o DualSense"* como **um** aparelho, e o §2
acima ainda se chama *"o report de saída `0x02`"*. **O `0x02` é o report do
cabo.** Por rádio o aparelho declara outra coisa, e a diferença não é de
detalhe: é de **quantos** reports de saída existem. Isso é estrutural, e é a
razão de esta seção morar entre o §2 e o §3.

Medido em **15/08/2026**, de madrugada, na máquina do usuário. A medição completa, com
os MACs e o passo a passo, está em
a escada que responde.

### O instrumento, declarado — porque instrumento mente mais que produto

- **O arranjo é a medição.** Quatro DualSense, **dois no cabo e dois no rádio ao
  mesmo tempo**. Sem esse arranjo não há nada aqui: é ele que
  garante que toda diferença observada seja do **transporte**, e não do
  aparelho, do dia, do kernel ou da máquina. O mesmo instrumento, no mesmo
  minuto, nos quatro.
- **A leitura dos descritores é passiva:**
  `/sys/class/hidraw/hidrawN/device/report_descriptor`. Nenhum byte foi escrito
  em controle nenhum para levantar a tabela abaixo.
- **A parte que escreve** — o degrau que a lightbar respondeu — usou `hidraw`
  cru com o **daemon parado** e com autorização do dono do aparelho, e teve **controle positivo e
  controle negativo** no mesmo desenho. Ver *"o instrumento que mentiu"*, mais
  abaixo.
- **O veredito é o olho de quem confere.** Nenhuma linha desta seção se apoia no valor de
  retorno de uma escrita.

### O que cada transporte declara — LIDO NO DESCRITOR

**Cabo: 289 bytes de descritor. Rádio: 320.** Do mesmo modelo de controle, no
mesmo minuto.

| id | CABO | RÁDIO |
|---|---|---|
| `0x02` | OUTPUT 47 B | — |
| `0x31` | — | OUTPUT 77 B **e** INPUT 77 B |
| `0x32` | — | OUTPUT 141 B |
| `0x33` | — | OUTPUT 205 B |
| `0x34` | — | OUTPUT 269 B |
| **`0x35`** | — | OUTPUT 333 B — **é o report de ÁUDIO**, medido em 10/09/2026 |
| `0x36` | — | OUTPUT 397 B |
| `0x37` | — | OUTPUT 461 B |
| `0x38` | — | OUTPUT 525 B |
| `0x39` | — | OUTPUT 546 B |
| `0xF6` | — | FEATURE 546 B |

**GRAU: LIDO NO DESCRITOR** para a tabela inteira — é o que os quatro aparelhos
declaram, não o que alguém supõe que eles façam.

Três leituras, e as três são aritmética, não interpretação:

1. **O cabo tem UM output; o rádio tem NOVE.** De `0x31` a `0x39`.
2. **A escada sobe de +64 bytes por degrau, e o último degrau é curto.** De
   `0x31` a `0x38`: 77, 141, 205, 269, 333, 397, 461, 525 — **oito valores,
   sete degraus de exatamente 64** (525 - 77 = 448 = 7 x 64). O `0x39` seria
   589 se a progressão continuasse, e é **546**. O que isso significa **não foi
   medido**; o que se pode escrever é que o `0x39` é o **teto**, não o oitavo
   degrau da mesma escala.
3. **O `0xF6` só existe por rádio, e é FEATURE, não OUTPUT** — 546 bytes, o
   mesmo tamanho de payload do `0x39`. A coincidência de tamanho é **observação**,
   não conclusão.

**O descritor confere com dois números que esta árvore já tinha, e essa é a
melhor prova de que a leitura está certa.** O tamanho declarado é payload; o
`hidraw` conta o byte de id junto:

| declarado | `+1` do id | onde este número já estava |
|---|---|---|
| `0x31` 77 B | **78** | os dois tamanhos de `0x31` do driver desta máquina: `hid-playstation.c:143` (entrada) e `:147` (saída) |
| `0x32` 141 B | **142** | os 142 bytes do `0x32` que este projeto mediu ao vivo em 25/07 (§3) |
| `0x39` 546 B | **547** | — |
| `0xF6` 546 B | **547** | a linha do `0xf6` no censo dos dezessete, mais abaixo |

Duas medições feitas por caminhos independentes, em datas diferentes, caem no
mesmo número. **GRAU: LIDO NO DESCRITOR** para a coluna da esquerda, com as
outras duas colunas servindo de conferência.

### O canal transporta os 552 bytes — MEDIDO NO APARELHO

`btmon` durante as escritas, com os controles do rádio na mesa:

```
< ACL Data TX  Handle 3  dlen 83     (0x31 de  78 B + 5)
< ACL Data TX  Handle 3  dlen 147    (0x32 de 142 B + 5)
< ACL Data TX  Handle 3  dlen 105    (0x32 de 100 B + 5, o controle negativo)
< ACL Data TX  Handle 3  dlen 552    (0x39 de 547 B + 5)
```

Os quatro fecham em `+5` sobre o tamanho do report — os cabeçalhos L2CAP e
HIDP. **O enlace Bluetooth não é o limite:** ele carregou os 547 bytes do `0x39`
num **único** `ACL Data TX`, e isso está no rastro, não na expectativa. Quem
suspeitar que "o rádio não daria conta de um pacote desse tamanho" tem aqui a
captura que responde.

### O firmware EXECUTA os degraus — MEDIDO NO APARELHO

Este é o achado, e o método importa mais que o resultado, porque é o método que
permite refazer.

**A variável única é o report ID.** O mesmo `common` de 47 bytes, pedindo cor de
lightbar (`valid_flag1 = 0x04`, RGB em `common[44..46]`), com o envelope BT
completo, foi mandado por **ids diferentes**. O usuário olhando a lightbar do controle
BRANCO, no rádio:

| passo | report | pedido | **o que o usuário viu** | papel |
|---|---|---|---|---|
| 1 | `0x31` 78 B | vermelho | **vermelho** | **controle positivo** — a rota conhecida funciona |
| 2 | `0x31` 78 B | apagar | apagou | volta ao zero, para o passo seguinte não herdar |
| 3 | **`0x32` 142 B** | verde | **VERDE** | o degrau |
| 4 | `0x31` 78 B | apagar | apagou | volta ao zero |
| 5 | **`0x39` 547 B** | azul | **AZUL** | o teto da escada |
| 6 | `0x31` 78 B | apagar | apagou | fecha |

**O que está provado, e é só isto:** o firmware **lê e executa** reports de
saída de 142 e de 547 bytes por rádio, e processa neles **o mesmo `common` de 47
bytes** que processa no `0x31`. Os degraus não são declaração vazia no
descritor: são reports vivos. **GRAU: MEDIDO NO APARELHO.**

**Os dois limites deste ensaio, e eles são parte do resultado — não rodapé:**

1. **Foram tentados TRÊS ids: `0x31`, `0x32` e `0x39`.** Os degraus `0x33` a
   `0x38` **nunca foram tentados**. Que eles executem é expectativa razoável
   pela forma da escada, e expectativa não é medição — o título desta subseção
   diz *"os degraus"* e o que o usuário mediu foram dois deles, acima do `0x31`.
2. **Foi UM aparelho: o branco** (`hw 0x0711`, BDM-050), por rádio. O outro
   controle que estava no rádio na mesma mesa — o vermelho, `hw 0x0811` — não
   foi tentado. Esta página já mediu, no *censo dos dezessete*, que **o layout
   de um feature muda com a série de software** do mesmo modelo; N=1 é o
   bastante para derrubar um "impossível", e não é o bastante para escrever
   "o DualSense faz". Repetir os seis passos no segundo aparelho é o ensaio mais
   barato que esta frente tem.

O apagar entre um degrau e o outro não é cerimônia: sem ele, uma cor que
sobrevivesse do passo anterior seria lida como obediência do passo seguinte — e
esta página já mediu que **o firmware guarda a cor sem reforço nenhum**, por 136
segundos cronometrados (§5). Era exatamente a armadilha deste ensaio.

### O envelope BT completo — a receita que funciona, medida

Isto estava **só no código** desta árvore, nunca nesta página. É a forma com que
os reports acima foram montados, e é a única forma que **se sabe funcionar** por
rádio.

**A ressalva de escopo, e a ressalva é do mesmo tamanho do achado:** o que está medido é que **este
envelope inteiro funciona**. **Ninguém aqui removeu uma peça de cada vez** para ver qual das peças o
firmware exige — nem o tag, nem o número de sequência, nem o CRC. Que o tag seja obrigatório vem
do **comentário do driver da Sony**, não de ensaio do Hefesto. A armadilha desse ensaio está
nomeada logo abaixo: uma escrita malformada **"dá certo"** para quem olha o valor de retorno. O
ensaio do número de sequência existe desde 15/10/2026 (`scripts/ensaios/a_sequencia_do_radio.py`,
com o CRC errado de controle negativo); a linha medida entra aqui quando ele rodar no aparelho.

```
[0]      = report id          (0x31, 0x32, ... 0x39)
[1]      = seq << 4           numero de sequencia, rola em 16, nibble baixo zero
[2]      = 0x10               tag magico OBRIGATORIO
[3..49]  = o common de 47 bytes, identico ao do cabo
[...]    = o resto ate o tamanho declarado daquele id
[N-4..N] = CRC-32, semente 0xA2, sobre tudo que veio antes
```

| parte | grau | onde se confere |
|---|---|---|
| `[0]`, `[1]`, `[2]`, `[3..49]` | **LIDO NO FONTE** | a `struct dualsense_output_report_bt` em `hid-playstation.c:351-359`; o `DS_OUTPUT_TAG` em `:203`, sob o comentário *"Magic value required in tag field of Bluetooth output report"* de `:202`; o `seq_tag` montado em `:1386-1396` |
| CRC-32 semente `0xA2` | **LIDO NO FONTE** | `PS_OUTPUT_CRC32_SEED` em `hid-playstation.c:137`, aplicado em `:1437`; as três sementes já estão no §7 |
| **a receita inteira funcionando em `0x32` e `0x39`** | **MEDIDO NO APARELHO** | a tabela de seis passos acima |

Sobre o `[2] = 0x10`, o comentário do próprio driver da Sony é honesto e continua
valendo: *"Tag must be set. Exact meaning is unclear."* **Ele é obrigatório e
ninguém sabe por quê** — inclusive quem o escreveu.

**O `common` de 47 bytes vale igual nos três ids medidos.** Ou seja: tudo que o
§2 desta página diz sobre `common[0..46]` continua valendo dentro de um `0x32`
ou de um `0x39`. Não há um segundo mapa a aprender para os primeiros 47 bytes.

### O instrumento que mentiu, e o controle negativo que o pegou

**`os.write()` num `hidraw` devolve sucesso quando o KERNEL aceita a entrega.
Ele não espera veredito do firmware.**

A primeira tentativa deste ensaio concluiu *"aceitou"* para os quatro pacotes —
**inclusive para o controle negativo**, um `0x32` de 100 bytes, tamanho errado
de propósito, que tinha de ser recusado. O `btmon` mostra que o pacote errado
**foi transmitido** (`dlen 105`, na captura acima): o kernel aceitou, o rádio
carregou, e nada disso é o firmware concordando.

Sem o controle negativo, esta seção teria afirmado o degrau **sem tê-lo medido**,
com um instrumento que não aferia coisa nenhuma. É a regra do projeto se pagando —
*"o instrumento mente mais que o produto"* — e a consequência é regra, não
anedota: **todo ensaio desta família nasce com controle positivo E negativo, e o
veredito é o olho de quem confere, nunca o valor de retorno da escrita.**

### O que isto NÃO prova — e a falácia que começa aqui

**A frase honesta, e é a frase que deve ser copiada quando alguém citar esta
seção:** *o canal existe, o firmware responde, e o conteúdo do payload ainda não
foi identificado.* 15/08/2026.

**HIPÓTESE, e só isso:** que os bytes além do `common` sejam áudio. A hipótese é
**forte** — o controle já está inteiramente servido pelos 47 bytes; não há outra
função de controle conhecida que precise de 469 bytes adicionais; e o PS5 manda
som para este mesmo aparelho. Mas é hipótese, e escrever *"descobrimos o áudio
por Bluetooth"* ou *"a ponte funciona"* seria falso nas duas metades: **não
funciona, e não há ponte.** Há um canal que responde.

ATENÇÃO: **FALÁCIA DO CANAL QUE RESPONDE** — batizada aqui em 15/08/2026, e é a
gêmea da *falácia do perfil ausente*. A primeira conclui **impossibilidade** a
partir de **ausência de achado**; esta conclui **função** a partir de
**resposta**: *"o canal aceitou o que mandei, logo ele faz o que eu esperava
dele"*. Um canal que executa um `common` de 47 bytes provou que executa um
`common` de 47 bytes. Nada além.

**O ensaio que decide, e ele é o próximo:** mandar o mesmo degrau com **conteúdo
variado nos bytes extras** e observar se a cor ainda obedece. Se obedecer
sempre, o excedente é ignorado naquela posição; se alguma variação quebrar a
obediência, o excedente **tem estrutura** — e é onde o formato mora. Variável
única, com o controle na mão do usuário.

**O suspeito seguinte é o `0xF6`**, o FEATURE de 546 bytes que só existe por
rádio. **HIPÓTESE:** negociação — dizer ao controle qual codec e qual taxa vêm
a seguir. O que sustenta a suspeita é que o **microfone** por rádio já atravessa
em Opus dentro do input `0x31` (§3); se a entrada é Opus, a saída provavelmente
também. **Nada disso está medido**, e o censo dos dezessete registra que o
`0xF6` lido **sem comando prévio** volta vazio.

**E vazio não decide nada** — nem a favor, nem contra. Esta página chegou a
escrever que o vazio era *"a assinatura da família que responde ao que foi
pedido antes, não a de um report morto"*, e a frase saiu em 15/08/2026, no
mesmo dia em que foi escrita: **um resultado nulo é compatível com as duas
leituras**, e um report que nunca responde a nada devolve exatamente a mesma
coisa. A ideia de que a família `0x80`-`0x83` e `0xF0`-`0xF7` *"responde ao que
foi pedido antes"* vem do caminho da cor, que esta página marca como **caminho
identificado e NÃO medido por nós**; e **ninguém provocou o `0xF6`** com escrita
nenhuma. Concluir que ele está vivo porque veio vazio é a **falácia
do canal que responde** de cabeça para baixo — e a falácia morde de novo aqui se a
deixarmos.

### O crédito, que não é de quem escreveu esta seção

A palavra *"impossível"* caiu duas vezes no mesmo dia, e as duas vezes por causa
da própria medição. De manhã pelo argumento: se no PlayStation tudo isso
funciona pelo BT, existe um meio físico ainda não descoberto, porque a
documentação oficial é focada no cabo; muita coisa dada como impossível já foi
feita (a barra de luz no BT, o microfone com processador AMD e kernel
problemático), e falta mapear com método para tirar os achismos do projeto.

De madrugada pelo aparelho. E a mesa 2+2 — o instrumento sem o qual nenhuma
linha desta seção existiria — **também foi decisão de produto**.

A regra que a decisão fixou no mesmo dia, tirar os achismos do projeto, é a que
manda esta seção parar onde parou. A primeira chance de usá-la foi contra a
nossa própria vontade de ter achado mais do que achamos.

---

## 3. Áudio — o caso do alto-falante relatado pelo usuário

O exemplo relatado: em Zelda Skyward Sword, o alto-falante do controle faz os barulhos
da espada, enquanto a TV toca o som normal do jogo.

**No PS5** o jogo abre uma **porta de áudio dedicada** ao alto-falante do pad,
paralela à saída principal. Não é mixagem: são portas diferentes. O SDK é fechado
(NDA), mas três reimplementações abertas da `sceAudioOut` concordam no
identificador (lidas em 12/10/2026; nenhuma declara de onde tirou os números, e
a concordância entre as reimplementações não prova independência, por isso não sobe o grau):

| o quê | valor | grau | fonte |
|---|---|---|---|
| porta do alto-falante do controle | `PADSPK = 4` | **MÉDIA** (fontes que concordam, origem não declarada) | `boykopovar/AnyPS5@d592d54e11:core/libs/prx/libSceAudioOut/src/AudioOut.cpp:24`; `shadps4/shadPS4@e0a46675:audioout.h:52` (API do PS4); `KytyPS5@df5b9b92:src/libs/audio.cpp:25-32` |
| porta da vibração | `VIBRATION = 10` | **MÉDIA**, idem | `boykopovar/AnyPS5@d592d54e11:core/libs/prx/libSceAudioOut/src/AudioOut.cpp:25`; `KytyPS5@df5b9b92:src/libs/audio.cpp:25-32` |
| API nova do PS5 (`AudioOut2`): alto-falante e vibração | `0x3` e `0x6` | **BAIXA** (fonte única) | `boykopovar/AnyPS5@d592d54e11:core/libs/prx/libSceAudioOut/src/AudioOut2PadMix.hpp:6-7` |
| canais de cada uma dessas portas | 1 **ou 2** | **BAIXA**: o fonte aceita os dois; que o PS5 aceite estéreo é SUPOSTO | `boykopovar/AnyPS5@d592d54e11:core/libs/prx/libSceAudioOut/src/AudioOut2PadMix.cpp:9-10` |
| volume padrão do alto-falante | 11626 de 32768 (−9 dB), ajustável por `sceAudioOutSetMixLevelPadSpk` | **MÉDIA** no PS4 (`shadps4/shadPS4@e0a46675:audioout.h:23`, comentário «default -9db»), **BAIXA** no PS5 (a AnyPS5 é a única) | `boykopovar/AnyPS5@d592d54e11:core/libs/prx/libSceAudioOut/src/AudioOut.cpp:31` |

O Hefesto não usa nenhum desses números: sob Proton o jogo acha o alto-falante
pelo dispositivo de áudio do controle (seção «Como um jogo endereça esse
canal»), e o `0x3` do `OUTPUT_PATH_SEL` abaixo é outra coisa, um campo do report.

**Com o microfone do controle aberto, o PS5 enfraquece a vibração e o gatilho.**
**MÉDIA.** O nome da função `scePadSetVibrationTriggerEffectWeakWhileEmbeddedMicInUse`
está na tabela de exportação da AnyPS5
(`boykopovar/AnyPS5@d592d54e11:core/libs/prx/libScePad/Export.cpp:260-263`, um
stub que não faz nada), e a imprensa descreve o comportamento: ligado o
microfone, o sistema força «Fraco» na vibração e no gatilho
(<https://www.laptopmag.com/news/ps5-dualsense-mic-weakens-adaptive-triggers-heres-how-to-turn-it-off>).
Nenhum documento da Sony. **Se o Hefesto deve imitar isso NÃO está decidido**;
pesa porque o único microfone de quem joga no PC pode ser o do DualSense.

**No hardware, a rota é um campo do report**, e está documentada — ALTA:

```
audio_control (byte 7):
  bit0 FORCE_INTERNAL_MIC     bit1 FORCE_HEADSET_MIC
  bit2 ECHO_CANCEL            bit3 NOISE_CANCEL
  bits 4-5  OUTPUT_PATH_SEL:
     0 = estéreo -> fone
     1 = canal L -> fone (mono)
     2 = L -> fone,  R -> ALTO-FALANTE     <-- o caso Zelda
     3 = canal R -> alto-falante interno
  bits 6-7  INPUT_PATH: 0 ambos, 1 chat, 2 ASR
```


### O canal SFX, medido: qual canal ALSA alimenta o alto-falante

O `OUTPUT_PATH_SEL` diz o que o FIRMWARE faz com os canais; ele não diz de onde
os canais vêm. Por USB o DualSense é uma **placa de som de quatro canais**, e o
mapa canal→destino foi medido com a orelha do usuário em 16/08/2026, um canal por vez,
com o nó do PipeWire mantido em `RUNNING` (`docs/data/ensaios.csv`):

| canal ALSA | posição | destino físico | ensaio |
|---|---|---|---|
| 0 | `front-left` | fone L — **nada** sem headset | `sfx-canal0-nao-alimenta` |
| 1 | `front-right` | fone R com headset, **ALTO-FALANTE** sem | `sfx-canal1-e-o-alto-falante` |
| 2 | `rear-left` | atuador voice-coil (não soou) | `sfx-canal2-nao-alimenta` |
| 3 | `rear-right` | atuador voice-coil (não soou) | `sfx-canal3-nao-alimenta` |

**O canal SFX é, portanto, o `front-right`** — e o `OUTPUT_PATH_SEL` é a chave
que decide se ele sai no fone ou no alto-falante. Com headset plugado o fone
manda por cima da rota (`sfx-o-fone-manda-por-cima`), e as rotas 2 e 3 foram
exercidas as duas (`sfx-rota2-sem-fone`, `sfx-canal1-e-o-alto-falante`).

ATENÇÃO: **o `front-left` é perdido quando não há headset.** Com um arquivo de
quatro canais NATIVOS, grave só no `front-left`, o usuário ouviu só o `front-right`
(`sfx-so-o-R-chega`). Quem mandar uma mistura estéreo para o sink do controle
esperando que o alto-falante toque os dois canais está mandando metade para o
pino do fone. O que acontece com um arquivo de DOIS canais no mesmo sink de
quatro **está em disputa** — ver a nota de 17/09/2026 em
`sfx-o-pipewire-e-que-misturava`: ou a conversão 2→4 soma L+R no `front-right`,
ou o `upmix` `psd` do PipeWire 1.6.8 leva o L aos dois atuadores. As duas
explicações produzem o mesmo relato, e o caderno não guardou o conteúdo por
canal do arquivo daquela passada.

### Como um jogo endereça esse canal — no PS5 e sob Proton

No PS5 a porta é dedicada e o SDK é fechado (acima). **No PC o mecanismo é outro, é
público, e não é mixagem: o jogo abre o controle como um SEGUNDO dispositivo de
áudio**, além da saída principal. `ValveSoftware/Proton#5900` (a issue de
compatibilidade das features avançadas do DualSense) lista as três formas com
que os jogos de Windows acham esse dispositivo:

| forma | quem usa, segundo a issue |
|---|---|
| nome do dispositivo de áudio contém `Wireless Controller` | Final Fantasy XIV, FF7R |
| `BaseContainerID` do HID → primeiro `MMDevice` com o mesmo `ContainerID` | Ghostwire: Tokyo, Deathloop |
| `BaseContainerID` do HID → `SetupDi` até achar o áudio | Deathloop (alto-falante) |

As três precisam da mesma coisa: **o dispositivo de áudio de 4 canais e o HID
casados pela mesma identidade de container**. Era isso que faltava sob Proton, e
é isso que o **GE-Proton 11-4** fechou; o **11-6** refez o caminho pelo `dsound`.
Os dois requisitos que a issue põe em cima: **USB antes de abrir o jogo** (o
rádio não publica placa de som) e **Steam Input desligado para controles
PlayStation**.

**O que isto significa para este projeto:** o canal sempre esteve no aparelho —
faltava o Proton achá-lo, e desde 16/09/2026 o pino do produto é o
`GE-Proton11-6-x86_64` exatamente por isso (`install.sh:3982-4035` (`PROTON_PIN_PY`), o passo `11a`). Num jogo
que fale DualSense nativamente, **o alto-falante não passa pelo Hefesto**: o
jogo abre o sink do controle sozinho. O nó `hefesto_som_<marca>` e o `mix`/`sfx`
de `integrations/alto_falante_bt` são para o resto — o jogo que não sabe o que é
um DualSense.

### O que isso corrige na medição do Hefesto

Em 01/08 mediu-se a curva do volume do alto-falante: **mudo até 38, satura em
102** — 60% do curso inerte. A explicação está aqui: o driver desta máquina,
para fazer o alto-falante soar quando o fone sai, escreve **três** campos —
`assets/dkms/hid-playstation/hid-playstation.c:1536-1552`, no ramo `else` da
borda de `DS_STATUS1_HP_DETECT`:

```c
common->audio_control  = FIELD_PREP(...OUTPUT_PATH_SEL, 0x3);   /* a ROTA */
common->speaker_volume = 0x64;                                  /* 100 */
common->audio_control2 = FIELD_PREP(...SP_PREAMP_GAIN, 0x2);    /* o PRÉ-AMP */
```

Este projeto escreve **só o volume**. Os 64 passos úteis são a assinatura de
estar mexendo em um de três botões — e o `0x64` que o driver escolhe é
exatamente o topo da faixa medida aqui. **A medição do Hefesto e o driver
concordam**, e o que falta é o pré-amp e a rota. (O comentário do próprio fonte,
em `:1514`, diz que a faixa aceita parece ser `[0x3d..0x64]`.)

> **NOTA DATADA — 11/08/2026: o parágrafo acima descreve o produto de 01/08,
> e induz a refazer trabalho já feito.**
>
> *"Este projeto escreve só o volume"* **caducou**. Os três campos são
> escritos hoje, e cada um tem endereço:
>
> | campo | onde é escrito | grau |
> |---|---|---|
> | volume, `common[5]` | o laço dos quatro bytes de áudio — `_AUDIO_COMMON_OFFSETS` em `core/backend_pydualsense.py:714-715` | **ALTA** — lido no código |
> | pré-amp, `common[37]` | `core/backend_pydualsense.py:1716-1718`, com o `VALID_FLAG1_AUDIO_CONTROL2_ENABLE` em `:1804-1806`; o valor padrão `0x2` é o `SP_PREAMP_GAIN_PADRAO` em `core/ds_output_report.py:93` | **ALTA** — lido no código |
<!-- ENDEREÇOS REAPONTADOS em 20/09/2026: um ajuste acrescentou a
     exposição do nó sob pedido ao `backend_pydualsense.py` e ao `lifecycle.py`
     (o `hidapi` não aceita fd, e com o nó nascendo `0600 root` o handle de
     controle precisa do nó exposto DURANTE o open), e as citações desceram.
     As AFIRMAÇÕES não mudaram — só onde as afirmações abrem. O mapa do reaponte foi o
     diff HEAD->árvore linha a linha, e o oráculo foi o próprio
     `scripts/validar-citacoes-de-linha.py --all`: 3285 citações conferidas
     antes e depois, o mesmo número, zero podre. -->
<!-- ENDEREÇOS REAPONTADOS em 09/09/2026: um ajuste acrescentou a função
     `byte_do_volume_do_microfone` e os dois métodos de posse do `common[6]` ao
     `backend_pydualsense.py`, e as citações de áudio desceram ~57 linhas. As
     AFIRMAÇÕES não mudaram — só onde as afirmações abrem. O mapa do reaponte foi o diff
     HEAD->árvore, linha por linha, e o símbolo prometido foi conferido dentro
     de cada faixa nova: reaponte por aritmética foi o que já pôs `:789` no meio
     de um docstring. -->
<!-- ENDEREÇOS REAPONTADOS em 01/09/2026: um ajuste acrescentou
     a leitura disciplinada do byte de áudio e o contador de bordas ao
     `backend_pydualsense.py`, e as citações de áudio desceram ~59 linhas.
     As AFIRMAÇÕES não mudaram — só onde as afirmações abrem. -->
<!-- ENDEREÇOS REAPONTADOS em 25/08/2026: um ajuste acrescentou
     `set_primary_change_observer` e a reserva de posto ao
     `backend_pydualsense.py`, e as três citações de áudio desceram ~21 linhas.
     As AFIRMAÇÕES não mudaram — só onde as afirmações abrem. -->

> | rota, `common[7]` bits 4-5 | `core/backend_pydualsense.py:755-770` (`_byte_da_rota`) | **MEDIDO** — com a orelha do usuário em 02/08, rota 3 audível, rota 0 sem fone inaudível |
>
> *(Os endereços das duas primeiras linhas foram REAPONTADOS em 13/08/2026: eles
> apontavam para `:780-782`, `:783-790`/`:789` e `:2695`, que a refatoração do
> `_build_common` mudou de lugar — `:789` caiu no meio de um docstring e o flag
> passou a viver em `:937`. As afirmações não mudaram; só o endereço estava
> podre. Desde então [`validar-citacoes-de-linha.py`](https://github.com/Hefesto-Team/hefesto-dualsense4unix/blob/c0d5ee7b0f/scripts/validar-citacoes-de-linha.py) abre cada endereço
> deste documento e reprova quando ele não contém o que promete.)*
>
> *(REAPONTADOS de novo em 14/08/2026, e o motivo é o mesmo de sempre: um
> ajuste acrescentou um import no topo de `backend_pydualsense.py` e
> **empurrou o arquivo inteiro uma linha para baixo**. `:937` virou `:938` e a
> faixa do `_byte_da_rota` virou `:286-316`. Endereço podre é fato errado, e
> fato errado se substitui — a afirmação continua a mesma.)*
>
> *(REAPONTADOS de novo em 15/08/2026, mesmo motivo: um ajuste pôs
> lock no `writeReport` e guarda de leitura vazia no `sendReport`, e as linhas
> novas empurraram o `_build_common` para baixo. `:930-932` virou
> `:1063-1065`, e `:936-941`/`:938` virou `:1066-1073`/`:1070`. As afirmações
> continuam as mesmas.)*
>
> *(REAPONTADOS de novo em 16/08/2026, e desta vez o empurrão veio do próprio
> áudio: um ajuste acrescentou ao `_PinnedPyDualSense` o volume que
> nasce em 100% — as três faixas desceram ~39 linhas. `:1063-1065` virou
> `:1102-1104`, `:1066-1073`/`:1070` virou `:1105-1112`/`:1109`, e o
> `_byte_da_rota`, que estava em `:286-316`, virou `:338-368`. Quarto reaponte
> em quatro dias, e nenhuma afirmação mudou em nenhum deles: é exatamente o
> trabalho que [`validar-citacoes-de-linha.py`](https://github.com/Hefesto-Team/hefesto-dualsense4unix/blob/c0d5ee7b0f/scripts/validar-citacoes-de-linha.py) existe para tornar
> barato — sem ele o endereço apodrece calado, e o próximo a ler abre o arquivo
> no lugar errado e conclui que a afirmação é falsa.)*
>
> *(Reaponte de 23/08/2026, mesmo motivo mecânico: o P4 pôs `_resolver_escopo`
> e `_casar_key` como funções de módulo em `:491` e desceu o resto ~73 linhas.
> `:1120-1122` virou `:1193-1195` e `:1123-1130`/`:1127` virou
> `:1196-1203`/`:1200`. Nenhuma afirmação mudou.)*
>
> **E a medição da curva caducou junto, que é o efeito mais caro deste
> parágrafo.** O *"mudo até 38, satura em 102"* foi levantado **sem** o
> pré-amp, num caminho de código que não existe mais. O número continua
> verdadeiro sobre o que foi medido em 01/08 e **deixou de descrever o produto
> de hoje**; a curva **com** pré-amp é **não medida**. Quem citar os 64 passos
> úteis como propriedade do hardware está citando uma medida que mediu outra
> coisa.
>
> Só o **quarto** item do áudio de saída continua não escrito, e ele não é
> registrador nenhum: são os **dados** de PCM (a §7, itens 14 a 17). Não
> confundir *"o Hefesto não toca som"* com *"o Hefesto não mexe no
> alto-falante"*.

### Haptics VCM — ALTA para USB, MÉDIA para Bluetooth

- **Por USB é ÁUDIO.** O DualSense é uma placa USB Audio de **4 canais**:
  **canais 1-2 = fone/alto-falante, canais 3-4 = os dois motores voice-coil.**
  O jogo toca PCM nos canais traseiros. Em Linux, o perfil precisa ser
  `Analog Surround 4.0` e o node precisa expor FL/FR/RL/RR.
- ATENÇÃO: **O bit que MATA os haptics, e que o motor exige:** `valid_flag0` bit1
  (`HAPTICS_SELECT`). O SDL o liga em **todo rumble**, com o comentário
  `// Disable audio haptics`. Quem asserta esse bit troca os VCM de "PCM do jogo" para
  "rumble emulado". **ALTA**, medido no aparelho em 26/10/2026 (cabo e rádio, na mão de quem
  testou, estímulos alternados, sem dizer o esperado):
  - **o motor só obedece ao report com o `HAPTICS_SELECT`** (com o `0x04` do `valid_flag2` na
    v2). O `COMPATIBLE_VIBRATION` sozinho e a forma `0xfc`/`0xc1` do daemon, sem o bit, chegam
    ao fio e **não vibram**;
  - **o bit cala o PCM dos canais 3-4 e fica preso** até chegar um report sem `0x01` nem
    `0x02` (o «leaving emulated rumble bits off» do SDL). O report do kernel que para a
    vibração (`02 02 00 00`) deixa o controle preso; uma soltura (todos os flags a 0) o solta;
  - no **rádio** o `0x36` da ponte levava o `common` zerado em todo quadro (~94 por segundo):
    cada quadro era uma soltura, e o motor pelo `0x31` não durava um quadro com a ponte de pé.
    Desde 31/10/2026 o `0x10` neutro vai só junto do bloco `0x12`, que sem ele não vibra
    (ensaio de 03/10); o quadro só de som sai sem o `0x10` (o som toca sem ele, mesmo ensaio) e
    não solta o motor que o jogo acendeu. **INFERIDO** do mecanismo; o motor do jogo vivo com o
    som no alto-falante pelo rádio se mede no aparelho;
  - a vibração tocada **como áudio** (um seno de 60 Hz nos canais 3-4) se sente nos dois
    transportes, e só no controle que o recebe.
  Logo, motor e háptica por áudio não andam juntos pelo report: com a háptica tocando, a
  vibração do jogo vai como áudio no endpoint e o report sai sem os dois bits.
- **Por Bluetooth não é áudio, é HID** — palavras do autor do driver:
  *"special HID packets using Bluetooth"*. Corpo TLV, o bloco `0x12` (a tag `0x92`
  no report) para a háptica (64 bytes), CRC-32 semente `0xA2`. PCM de 3000 Hz, 2
  canais, 8 bits com sinal. **O `0x32` só toca com o bloco `0x11` (o `0x91`,
  AudioControl) ANTES do `0x12`: sem ele o voice-coil não vibra** — **ALTA**,
  medido no aparelho em 18/09/2026 (`scripts/ensaios/historico/a_haptica_pelo_radio.py`),
  e o `0x11` não é opcional. **O que o produto escreve é o `0x36` combinado**,
  de 398 B, com os quatro blocos num quadro só (`0x11`, `0x10`, `0x12` e o som
  em `0x13`/`0x16`), desde 03/10/2026, provado no aparelho:
  `integrations/alto_falante_bt.py:551` (`DEGRAU_COMBINADO`).

> **NOTA DATADA — 11/08/2026: CONTRADIÇÃO INTERNA EM ABERTO, e não é a que
> parece.**
>
> A linha acima e o `integrations/dualsense_bt_audio.py` discordam sobre o
> report que leva **os dados de áudio para fora** — e a discordância
> sobreviveu porque os dois falam de `0x32` em algum ponto:
>
> | fonte | diz | grau |
> |---|---|---|
> | esta página | os blocos TLV de áudio saem no report **`0x32`**, tag `0x12` | **BAIXA** — fonte única de comunidade (SAxense) |
> | `AUDIO_OUTPUT_REPORT_ID` e `AUDIO_OUTPUT_REPORT_LEN` em `core/ds_output_report.py:45-46` | o `0x32` é o **AudioControl** (liga/desliga do microfone, tag `0x11`); quem carrega háptico (`0x12`) e alto-falante (`0x13`/`0x16`) é o report **`0x39`** | **BAIXA** — lido do firmware `DS5Dongle`, não medido |
>
> **O `0x32` que este projeto mediu não decide a questão.** O que foi medido ao
> vivo em 25/07 é o `0x32` de **controle** — 142 bytes, TLV `0x11|0x80`, o
> byte que destrava o microfone (`AUDIO_OUTPUT_REPORT_ID` em `core/ds_output_report.py:45`).
> Isso não é o report de **payload**, e nunca foi. Ninguém aqui escreveu um
> byte de áudio de saída por rádio.
>
> **Não escolhemos um lado.** Os dois candidatos são de fonte única e nenhum
> foi medido nesta máquina; a coincidência do número `0x32` é exatamente o
> tipo de semelhança que produz alarme convincente e falso.
>
> **O ensaio que resolve:** ler o *report descriptor* do DualSense por
> Bluetooth e ver quais IDs de output existem e com que tamanho declarado — é
> como o `0x32` de 142 bytes já foi estabelecido (`85 32 09 32 95 8d 91 02`,
> o tamanho que o código usa, `AUDIO_OUTPUT_REPORT_LEN` em `core/ds_output_report.py:46`). Se houver um
> `0x39` no descritor, com tamanho compatível com dois blocos de 200 bytes, a
> contradição fecha sem tocar no controle. É leitura pura, sem escrita, sem
> risco.
>
> **O ensaio FOI FEITO em 15/08/2026, e a resposta é que a pergunta estava mal
> feita.** O descritor por rádio foi lido nos quatro controles do usuário. Não há
> `0x32` **ou** `0x39`: **há nove reports de saída, `0x31` a `0x39`**, e os dois
> candidatos estão os dois lá — o `0x32` com 141 bytes de payload (142 com o id,
> exatamente os 142 que este projeto mediu em 25/07) e o `0x39` com 546 (547 com o
> id). A tabela inteira está em *"Os reports de saída por transporte"*, logo
> acima do §3. **GRAU: LIDO NO DESCRITOR.**
>
> **O que o descritor fecha:** que os dois existem, com tamanho declarado, e que
> o firmware **executa o `common` de 47 bytes nos dois** — medido com a lightbar
> e o olho de quem confere. **O que o descritor NÃO fecha, e continua exatamente como
> estava:** qual deles carrega **os dados de áudio**. Nenhuma das duas fontes de
> comunidade foi confirmada nem derrubada, e **ninguém aqui escreveu um byte de
> áudio de saída por rádio.** Um id que aceita um `common` não é um id que toca
> som: é a **falácia do canal que responde**, batizada na mesma seção.

> **E FOI MEDIDO EM 10/09/2026: é o `0x35`.** A frase acima — *"ninguém aqui
> escreveu um byte de áudio de saída por rádio"* — **caducou no ensaio**,
> com o alto-falante do DualSense tocando por rádio pela primeira vez neste
> projeto. Os dois candidatos de comunidade estavam **os dois errados**: não é o
> `0x32` nem o `0x39`. É o quinto degrau, e o layout está logo abaixo.

### O som que saiu pelo rádio — o `0x35`, medido em 10/09/2026

**GRAU: MEDIDO NO APARELHO**, com a orelha do usuário como instrumento: 70 segundos
contínuos sem um corte, alcance testado, e a mordida do CRC calando o som.

```
report 0x35 · 334 B · UM quadro Opus · tag 0x13 · a cada 10,667 ms
write() no /dev/hidraw, com o daemon vivo e o hid-playstation ligado
sem primer · sem socket L2CAP · sem root · sem unbind
```

| onde | o quê |
|---|---|
| `[0]` | `0x35` |
| `[1]` | `seq << 4` |
| `[2]` | `0x11 \| 0x80` — tag AudioControl |
| `[3]` | `7` — comprimento do valor |
| `[4]` | `0xFE` — os sete enables. **O bit 0 é o microfone**; `0xFF` liga junto |
| `[5..9]` | `00 00 00 00 FF` — `audio_buffer_length` |
| `[10]` | contador de **QUADROS** de áudio, não de reports |
| `[11]` | `0x13 \| 0x80` alto-falante · `0x16 \| 0x80` fone |
| `[12]` | `200` — bytes do quadro |
| `[13..212]` | o quadro Opus — 48 kHz estéreo, 10 ms, **CBR 160 kbps** = 200 B exatos |
| `[330..333]` | CRC-32 LE, semente `0xA2` (= o byte HIDP `DATA\|OUTPUT`) |

**A CADÊNCIA É 512/48000 = 10,667 ms, e não 10 nem 20.** O aparelho consome
93,75 quadros/s; alimentá-lo a 20 ms dá 100 quadros/s — a taxa de estouro que o
`dualsense-neo` diagnosticou. Esta página dizia *"um report a cada 20 ms"*, e
isso **caducou**.

**QUATRO OUTRAS AFIRMAÇÕES DESTE PROJETO CAÍRAM NA MESMA CORRIDA:**

| o projeto dizia | a medição diz |
|---|---|
| *"o DS5Dongle é um dongle: prova report HID, não hidraw"* | **o hidraw basta.** Escrita direta em `/dev/hidraw`, no Linux, pelo BlueZ |
| *"o MTU do BlueZ pode ser a parede"* | **672 basta.** O `setsockopt`/1024 foi trabalho pago por nada, e deu silêncio |
| *"a escada `0x32`-`0x39` já foi variada"* | **não foi.** Os três arranjos do produto são todos `degrau=0x39`; nove passadas bateram no mesmo degrau |
| *"faltava o primer `0x31` que ARMA a rota"* | **toca desarmado.** A tag `0x13` do bloco de áudio já endereça o alto-falante |

**A MORDIDA QUE ESTAVA FURADA, e a regra que a mordida deixa:** a primeira mordida do
primer passou por engano — a mordida tocou sem primer logo depois de uma corrida COM
primer. **A rota persiste no firmware entre corridas**, então a mordida MEDIA a
memória do aparelho, não o primer. Refeita com `--desarmar` (um `0x31` pedindo
rota=fone, o padrão de fábrica), o usuário ouviu igual, e só então a hipótese caiu.

> **Mordida que não desfaz o estado da corrida anterior não mede o que promete.
> O aparelho tem memória, e a corrida sobrevive ao processo que a escreveu.**

O instrumento é `scripts/ensaios/o_som_pelo_035.py`. O produto **já tinha** o
codificador certo (`integrations/alto_falante_bt.CodificadorOpus`, CBR 160 kbps
sobre a `libopus` do sistema por `ctypes`) e o CRC — o que faltava era o
enquadramento. O layout vem do `HeadsetPlayMusic` de `awalol/dualsense-bt-haptics`.

**O QUE ISSO EXIGE DA MÁQUINA:** a `libopus` do sistema (`libopus.so.0`). O
`install.sh` já a instala — ver `_dep_presente "lib:libopus.so.0"` —, e desde
10/09 a biblioteca é dependência **do alto-falante por rádio também**, não só do microfone.

**A PONTE ESTÁ NO PRODUTO desde a tarde do mesmo 10/09**. O
texto acima dizia *"o `alto_falante_bt.py` monta `0x39` a 20 ms; o som de hoje
vive só no ensaio"* — **caducou em horas**:

* `ARRANJO_035` é o arranjo PADRÃO do módulo, provado byte a byte contra o
  ensaio em 64 combinações (a prova saiu do repositório em 12/12/2026);
* `PonteDeSomPorRadio` bombeia esse report, **uma ponte por controle**, com o
  hidraw e o monitor daquele controle;
* quem a constrói é `AltoFalanteSubsystem._casar_as_pontes`, e o subsystem
  entrou no daemon nas três pontas (registry, `run()`, `shutdown()`);
* `GerenciadorDeNosDeSom.reconciliar` guarda o par: **sem rota, sem nó** — o
  `module-null-sink` mudo não nasce nem por acidente.

**O QUE CONTINUA ABERTO É ENSAIO NO APARELHO, e é de quem o tem:** o **negativo de rota** (o mesmo
timbre mirado no HDMI não sai do controle) e o **teste cego**. Enquanto os dois
não acontecerem, `audio.alto_falante@dualsense` fica com `radio_aciona: não` —
por disciplina do Hefesto, não por dúvida sobre o que se ouviu.

### O microfone por rádio, e o driver que o desliga — 10/09/2026

**GRAU: LIDO NO FONTE do driver que este produto instala**, mais a assinatura
no journal do ensaio.

Um quadro de microfone por Bluetooth chega com o **mesmo `reportID` `0x31`, o
mesmo tamanho de 78 bytes e um CRC-32 válido** que um report de estado de
gamepad. **Só o bit 1 do byte 1 os separa.**

```
data[1] & 0x02  ->  este report carrega ÁUDIO, não estado de input
```

O `hid-playstation` **não consulta esse bit**. Ele checa o id, o tamanho e o
CRC, e aponta o `struct dualsense_input_report` para o payload — que é Opus
comprimido. As duas consequências foram medidas:

| onde cai | o que acontece |
|---|---|
| `ds_report->buttons[2]`, bit `DS_BUTTONS2_MIC_MUTE` | oscila com o áudio. Na borda de subida o driver inverte `ds->mic_muted` e escreve `POWER_SAVE_CONTROL_MIC_MUTE` — **desliga o microfone sozinho** |
| os eixos e os demais botões | recebem valores de áudio: **o cursor e o teclado se mexem sozinhos** |

**A segunda é a "entrada fantasma"**, relatada duas vezes nos ensaios. E a entrada fantasma
explica por que uma medição de 120 s do evdev deu ZERO: naquela corrida o
microfone não estava no ar, logo não havia quadro de áudio a ser lido como
botão. *Um zero só derruba a hipótese se a corrida tiver a condição que a
hipótese exige.*

**Isso fecha a hipótese de o firmware gatear o microfone** — o bit `MicMuted` oscilando a ~16,7 Hz com
o mic ligado e estável com ele desligado **é o kernel oscilando**, não uma
reação do firmware.

**E o corte do microfone em 1,1 s tem a cadeia inteira:** o gating oscila; o
debounce de 1,0 s do daemon (`MIC_SOSSEGO_S`) engole as primeiras transições; a
seguinte é aceita como o dedo do usuário no botão; o daemon desliga o microfone. Sem
o `0x32` o firmware para de oscilar, então nunca mais nasce borda e ele não
volta. No journal do ensaio, às 09:42 de 10/09:

```
mic_da_mesa_borda    mudo=True  repiques_engolidos=15  seq=1
bt_mic_palavra_do_usuario  ligado=False
```

**O NÚMERO, com o mesmo instrumento e a mesma duração, antes e depois:**

| | antes | depois |
|---|---|---|
| transições do bit `MicMuted` | **1231** | **1** |
| mediana da permanência | 6,0 ms | — (o bit ficou parado) |
| p95 | 27,0 ms | — |
| bordas contadas pelo daemon | ~28/s | **0** |
| bit estável por | — | **152 segundos** |

Com o microfone no ar e alguém falando, o microfone não enlouqueceu nem desligou. <!-- -->

**Isso prova a cadeia inteira.** O gating não era reação do firmware ao microfone
ativo — era o **kernel** mutando e desmutando, a partir de bordas que ele
inventava lendo áudio Opus como botão. Uma guarda de UMA LINHA curou os DOIS
sintomas de uma vez.

**AS DUAS CURAS, e as curas são de camadas diferentes:**

1. **A raiz** — `if (data[1] & DS_INPUT_BT_FLAG_AUDIO) return 0;` no ramo
   Bluetooth do parse (`patch/0003`). **INSTALADA E MEDIDA em 10/09/2026.** O módulo curado entrou pelo DKMS e foi carregado (o `srcversion` em memória foi de `E493EAD26536CF68977110C` para `CFB81A3D4C7FAA41489CCBD`), e os dois sintomas sumiram no mesmo instante.
   A raiz entra pelo caminho normal do `install.sh` (passo 3k);
2. **A defesa** — do lado do daemon, o gesto do botão deixou de ser a virada
   do bit `MIC_MUTE` de `status[1]` e passou a ser o próprio BOTÃO
   (`buttons[2]` bit 2), lido do report de ESTADO que já passa pela recusa do
   quadro de áudio (`core/backend_pydualsense.py`, `_registrar_borda_do_mic`,
   28/09/2026). O gating do bit não aperta botão nenhum, com ou sem o módulo
   recompilado. A sustentação de 300 ms que fazia esse papel desde 10/09 saiu
   junto: a sustentação olhava a virada do bit, e o bit virava também com a escrita de
   quem quer que mande no mudo — três bordas que o usuário não deu, no branco, na
   sessão de 28/09.

**A METADE EM PYTHON JÁ FAZIA A GUARDA CERTA DESDE 16/08/2026** —
`core/physical_report_reader.INPUT_FLAG_AUDIO`. A resposta existia numa linguagem e foi esquecida na outra; o teste
[`test_o_quadro_do_microfone_nao_e_botao.py`](https://github.com/Hefesto-Team/hefesto-dualsense4unix/blob/c0d5ee7b0f/tests/unit/test_o_quadro_do_microfone_nao_e_botao.py) trava as duas no mesmo
bit.

### Microfone

- **USB:** placa de áudio comum. Volume em `common[6]`, **máximo 0x40** (não
  0xFF). Caminho e processamento em `audio_control`. Mute em
  `power_save_control` bit4.
- **Detecção de jack — FONTE DESTA MÁQUINA:** `DS_STATUS1_HP_DETECT` (bit0) e
  `DS_STATUS1_MIC_DETECT` (bit1) **no report de entrada, byte 53**, definidos em
  `assets/dkms/hid-playstation/hid-playstation.c:177-178` (e o `MIC_MUTE` do
  bit2 em `:180`). Dá para saber se há fone sem adivinhar. Upstream isto veio
  com a série do jack de áudio da Collabora, no 6.18; aqui está lido no fonte
  que compilou o módulo carregado agora.
- **Bluetooth:** não há A2DP/HFP. Áudio Opus tunelado em HID — **mono, 48 kHz,
  quadros de 10 ms de 71 bytes**, dentro do report `0x31` com o bit1 do byte 1
  ligado. Este projeto já implementa a leitura.

### 3.1 O caminho de áudio pelo CABO, lido no descritor USB — 20/09/2026

**Grau: ALTA** (lido em `/sys/bus/usb/devices/<X>/descriptors`, 245 bytes, sem
servidor de som; o instrumento é
`scripts/ensaios/o_caminho_do_mic_no_cabo.py --descritor` e a gravação está em
[`mic-cabo`](https://github.com/Hefesto-Team/hefesto-dualsense4unix/tree/c0d5ee7b0f/tests/fixtures/mic-cabo)).

Pelo cabo o DualSense é uma placa **USB Audio Class 1** (`bcdADC=0x0100`):

| | |
| --- | --- |
| terminal de **captura** | `0x0402` — **«Headset»**, 2 canais, `wChannelConfig=0x0003` (FL\|FR) |
| ganho da captura | Feature Unit 5, `bmaControls[master]=0x03`; por canal, zero — por isso o `amixer` mostra `Mono: Capture` e não há balanço L/R |
| endpoint de captura | `0x82`, isócrono **assíncrono**, 2 × S16_LE × 48 kHz |
| terminal de **saída** | `0x0101` (USB Streaming) → Speaker `0x0301`, **4 canais** `0x0033` (FL\|FR\|RL\|RR) — os canais 3-4 são a háptica |
| driver | `snd-usb-audio`, por casamento de **classe**. Nenhuma linha de `hid-playstation` no caminho do microfone pelo cabo. |

**«S/PDIF» é rótulo do host, e não custa um byte.** Os dois códigos que
declarariam digital — `0x0602` («Digital audio interface») e `0x0605` («S/PDIF
interface») — **não aparecem no descritor**. A porta
`iec958-stereo-input` que o PipeWire mostrava até 17/09/2026 vinha do
`alsa-card-profile` da distro, e `iec958:CARD=…` resolve, pelo
`USB-Audio.conf` do `alsa-lib`, para `type hw` / `device 0` — **o mesmo e único
PCM da placa** (`/proc/asound/pcm` traz uma linha só). Não há dois caminhos de
captura a escolher.

**O que o nome custa, e custa:** a porta ativa não liga elemento de mixer de
captura nenhum, então o `Headset Capture Volume` (0…12288 = **0…+48 dB**) fica
fora do alcance do PipeWire — e, portanto, do produto e da tela. Lido em
repouso em 17/09 e de novo em 20/09/2026: **100% / +48,00 dB**, o topo da faixa.
Quem decide é a definição da porta ativa, e desde o UCM do Hefesto
(`assets/ucm/DualSense-HiFi.conf`) **o dono dessa definição somos nós**: o
`SectionDevice."Mic"` declara `CapturePCM` e `CapturePriority`, e nenhum
`CaptureVolume`/`CaptureMixerElem`. Quem vigia é
`_dualsense_porta_de_captura_status` em `scripts/doctor.sh`.

**FATO SUBSTITUÍDO:** a medição de 25/07/2026 mediu esse elemento em **31%**,
e o ensaio do cabo carregava os 31% como hipótese mais forte. O número caiu, e a
hipótese virou do avesso: não falta ganho — **sobra ganho, e ele não tem dono.**
Se esses +48 dB pioram o som depende de o ganho ser analógico ou digital, e isso
**não foi medido**: só o par controlado do `--ganho` separa, ele escreve no
mixer, e o valor final é decisão de produto.

**O `ctlerr=1` de `/proc/asound/cardN/usbmixer` NÃO é contador de erro.** Ele é
o `ignore_ctl_error` do mixer, e nesta máquina vem do quirk **do Hefesto**:
`/etc/modprobe.d/hefesto-dualsense-storm.conf` define
`quirk_flags=054c:0ce6:ignore_ctl_error|ctl_msg_delay_1m`, enquanto o parâmetro
global `ignore_ctl_error` continua em `N`. Ler `ctlerr=1` como «uma requisição
de controle falhou» é ler outra coisa que não o produto.

**Detecção de jack pelo cabo:** `Headphone Jack` e `Headset Mic Jack` existem
como controles ALSA, mas em `iface=CARD`, não `MIXER` — `amixer -c N cget
name='Headset Mic Jack'` **falha** com «Cannot find the given element». O
comando que lê é `amixer -c N contents` (ou `cget numid=<n>`).

---

## 4. Gatilhos adaptativos — a seção que corrige esta árvore

**Grau: ALTA** (a enum da Sony + três engenharias reversas independentes que
concordam: gist do Nielk1, `dualsensectl`, wiki do Game Controller Collective).

### Os modos, no fio

| byte | nome | status |
|---|---|---|
| `0x00` | **Off** | **MEDIDO AQUI** — ver a nota abaixo |
| `0x05` | **Off** | oficial |
| `0x21` | **Feedback** | oficial |
| `0x25` | **Weapon** | oficial |
| `0x26` | **Vibration** | oficial |
| `0x22` | Bow | não oficial, vivo no firmware |
| `0x23` | Galloping | não oficial |
| `0x27` | Machine | não oficial |
| `0x01`/`0x02`/`0x06` | Simple_Feedback / Weapon / Vibration | legado |
| `0x11`/`0x12` | Limited_Feedback / Limited_Weapon | legado |
| `0xFC`/`0xFD`/`0xFE` | **Debug — corrompem o estado. NÃO USAR** | — |

`MultiplePositionFeedback` e `SlopeFeedback` **não têm byte próprio**: são
`0x21` com o array de zonas. `MultiplePositionVibration` é `0x26`. Isso fecha
exatamente com os 7 modos da enum da Sony.

### O `0x00` também desliga — MEDIDO AQUI em 05/08/2026

Esta tabela listava só o `0x05` como Off, e essa omissão sustentou uma suspeita
inteira (defeito 2 daquela investigação): como **todo** caminho de
desligar desta árvore manda `0x00` — `off()`, `trigger.reset`, o release do
Modo Nativo, o fim de sessão de jogo — e a tabela não o reconhecia, concluiu-se
que *"Desligar" podia não desfazer*.

**Medido com a mão do usuário**, pelo IPC, com o daemon vivo: `Rigid` (`0x21` com as
dez zonas ativas, força 255) endurece o L2 — *"duro"*; `Off` (`0x00`) o solta —
*"soltou"*.

**Os dois bytes desligam.** O `0x05` é o que a enum da Sony chama de
`MODE_OFF`; o `0x00` é honrado pelo firmware do mesmo jeito, e é o que esta
árvore usa em produção desde sempre. Quem for unificar num só: é troca de
higiene, **não** correção de defeito — e a decisão está medida, não suposta.

### O lado, confirmado no aparelho — MEDIDO AQUI em 11/08/2026

**Grau: MEDIDO AQUI.** Ensaio `gatilho-lado-nao-esta-invertido`
(`docs/data/ensaios.csv:36`), com o controle na mão do usuário.

A tabela do §2 põe `right_trigger_motor_mode` em `common[10]` (autorizado por
`flag0 0x04`) e `left_trigger_motor_mode` em `common[21]` (`flag0 0x08`). Isso
era leitura de fonte; agora tem aceite no plástico. Autorizando **só** o
direito, o R2 endureceu e o L2 ficou solto. A suspeita de que o mapeamento de lado estivesse invertido nasceu numa
rodada anterior e foi **eliminada na mesma sessão**.

**A ressalva de método, e a ressalva vale mais que o resultado:** numa das rodadas o
lado que **não** foi autorizado ficou solto, e isso foi registrado, por engano,
como prova de que ele obedece. Não é. Um gatilho solto prova que o comando
**não vazou de lado** — é controle negativo, não obediência. A ressalva pegou o erro.

### O gatilho chega pelo RÁDIO, e o alvo por MAC é respeitado lá — MEDIDO AQUI em 12/08/2026

**Grau: MEDIDO AQUI**, ensaios `gatilho-esq-radio-1216` e `gatilho-esq-cabo-1216`
(`docs/data/ensaios.csv:63-64`) e `gatilho-dir-radio-isolado-2221`
(`ensaios.csv:67`), com quatro DualSense na mesa — dois no cabo, dois no rádio —
e o olho de quem confere em cada um.

Até 12/08 **nenhum** ensaio sustentava o efeito adaptativo por Bluetooth: a
afirmação vinha de leitura de código, e foi a verificação automática `grau-sem-ensaio` (12/08)
que flagrou a falta. Agora tem plástico atrás:

- **`Rigid[0,8]` aplicado só no L2**, às 22:16:53, nos quatro controles: **L2
  duro em todos os quatro**, cabo e rádio. O **R2 intocado** é o controle
  negativo do próprio ensaio — solto nos quatro —, e é ele que separa
  *"obedeceu"* de *"achei que estava diferente"*.
- **`Rigid[0,8]` só no R2 de UM controle do rádio**, mirado por `uniq` (o MAC),
  às 22:21:06: **só o mirado endureceu**; nos outros três o R2 seguiu solto.
  O ensaio prova duas coisas na mesma janela — o gatilho **direito** obedece por
  rádio, e o endereçamento por MAC é respeitado **no Bluetooth**. Sem o controle
  negativo dos três soltos, um `uniq` ignorado viraria broadcast e o isolamento
  seria ilusão.

**O que estes ensaios NÃO fecham:** continua valendo o que a lista de abertos diz
— só o modo `Rigid` foi exercitado, com **um** jogo de parâmetros, e o elemento
específico de que o efeito depende segue sem isolamento.

### O keepalive apaga o rumble de terceiros, mas NÃO o gatilho

**Grau: MEDIDO AQUI**, ensaios `gatilho-keepalive-8s`, `gatilho-keepalive-30s`
e `gatilho-quem-apaga-nao-e-o-keepalive` (`docs/data/ensaios.csv:29-30,37`).

Da medição do §2 (*"os bits não são porteiro dos bytes"*) veio uma previsão
natural: como os blocos de gatilho também saem em **todo** report, o keepalive
apagaria o efeito de gatilho de outro escritor pelo mesmo mecanismo com que
apagava o rumble. **A previsão foi medida e caiu.**

Um `Rigid` (posição 3, força 8) escrito por report cru **por fora** do daemon,
com o daemon **vivo** e o keepalive em 0,5 s, sobreviveu a 8 s e a 30 s — o L2
duro nas duas leituras, o R2 solto. O rumble, sob exatamente o mesmo keepalive,
morria em menos de meio segundo. **São mecanismos diferentes**, e o keepalive
está inocentado para o gatilho.

**O que ficou aberto, e é fenômeno sem suspeito:** aos **120 s** a leitura se
inverteu — o L2 solto e o R2 vivo. O resultado **não é
monotônico**, então não é decaimento. A leitura provável (e é **inferência**,
não medição) é que algo reaplicou o perfil ativo naquele intervalo, apagando o
efeito de terceiro no esquerdo e ligando o do perfil no direito. **Quem
reaplica, e com que período, não foi medido.**

### O empacotamento dos 11 bytes — e o erro que ele revela

```
byte 0    = modo
bytes 1-10 = parâmetros

Feedback  (0x21): [1,2] activeZones u16LE ; [3..6] forceZones u32LE
                  (3 bits por zona, valor = strength - 1)
Weapon    (0x25): [1,2] (1<<start)|(1<<end) ; [3] strength - 1
Vibration (0x26): [1,2] activeZones ; [3..6] amplitudeZones ; [9] frequency
Bow       (0x22): [1,2] (1<<start)|(1<<end) ; [3,4] (str-1) | (snap-1)<<3
Galloping (0x23): [1,2] zonas ; [3] secondFoot | firstFoot<<3 ; [4] frequency
Machine   (0x27): [1,2] zonas ; [3] ampA | ampB<<3 ; [4] frequency ; [5] period
```

**Os modos oficiais NÃO recebem posições cruas.** Recebem um **bitmask de zonas
ativas** e **forças de 3 bits com valor `força − 1`**.

### O que isso significa para `core/trigger_effects.py` — A CONFERIR NO HARDWARE

A tabela desta árvore herdou a nomenclatura opaca de uma engenharia reversa de
2020 (`Rigid_A/B/AB`, `Pulse_A/B/AB`). Decodificada contra as fontes acima:

| `TriggerMode` daqui | valor | o firmware entende |
|---|---|---|
| `RIGID_A` | 0x21 | Feedback (oficial) — hoje é o `FEEDBACK`, e sete presets o usam |
| `RIGID_B` | **0x05** | **OFF** — nenhum preset o manda mais |
| `RIGID_AB` | 0x25 | Weapon |
| `PULSE_A` | 0x22 | Bow |
| `PULSE_B` | 0x06 | Simple_Vibration |
| `PULSE_AB` | 0x26 | Vibration — os cinco presets que o usuário aprovou |
| `CALIBRATION` | 0xFC | **Debug — REMOVIDO da enum em 01/08; o `custom()` recusa 0xFC-0xFE** |

Desde a unificação dos nomes de gatilho, os nomes da coluna 1 são **alias** dos canônicos
(`FEEDBACK`, `WEAPON`, `VIBRATION`, `BOW`, `GALLOPING`, `MACHINE`) — eles
ficam porque estão em perfis no disco do usuário.

Consequência, se a decodificação estiver certa: `rigid()`, `simple_rigid()` e
`feedback()` mandam **OFF** — não fazem nada; `weapon()` **vibra** em vez de
resistir; e por aí.

**MEDIDO E CURADO em 01/08/2026.** O teste pela aba
Gatilhos e a decodificação se confirmou: o rígido e o desligado sem diferença,
a resistência sem efeito também, e o arco, o galope, o pulso e a metralhadora funcionando.

E a medição trouxe DUAS correções ao que estava escrito aqui:

1. **a previsão de que os cinco presets de `0x26` seriam idênticos ERROU.**
   Os cinco se sentem bem diferentes. O motivo é instrutivo — os
   `forces[0]`/`forces[1]` desta árvore caíam em cima do bitmask de zonas, e
   cada preset produzia um bitmask ACIDENTAL diferente. Os parâmetros chegam e
   surtem efeito nos modos não oficiais;
2. **o empacotamento errado é um defeito INDEPENDENTE do modo errado**, e a
   prova é o `0x25`: ele é o Weapon OFICIAL, estava com o número certo, e não
   fez nada. Os modos oficiais VALIDAM os parâmetros; os legados e os não
   oficiais não.

E o aceite de produto mudou o objetivo da correção: os dois nomes estão
certos, porque é essa a sensação de usar cada um. Os cinco que funcionam **não
foram tocados** — os bytes deles viraram dado, travados em
`tests/unit/test_trigger_canon_01.py`. Os sete que não faziam nada passaram a
mandar o modo oficial correto COM o bitmask de zonas.

**E refutou um bug registrado** (feito em 01/08, ver `trigger_effects.py`): o
registro anterior concluiu
*"o campo tem 3 bits, logo o máximo é 7 e a força 8 satura"*. A codificação real
é `(strength − 1) & 0x07` com `strength` em 1..8, e `strength == 0` significa
**zona inativa** — expresso no bitmask que esta árvore não escreve. Os 8 níveis
SÃO expressáveis.

> **NOTA DATADA — 11/08/2026: a unificação dos nomes não alcançou dois
> presets, e são justamente os dois de nome oficial.**
>
> A seção acima conta a leva curada. Conferido no código hoje, **dois efeitos
> continuam mandando o modo que esta própria tabela chama de errado**, e
> ninguém mediu se fazem alguma coisa:
>
> | função | manda | a tabela desta seção decodifica como | deveria ser |
> |---|---|---|---|
> | `weapon()` — `core/trigger_effects.py:275-280` | `PULSE_B` = **`0x06`** (`:43`) | Simple_Vibration, **legado** | `0x25`, o Weapon oficial |
> | `vibration()` — `core/trigger_effects.py:403-415` | `PULSE_A` = **`0x22`** (`:42`) | **Bow**, não oficial | `0x26`, o Vibration oficial |
>
> Eles ficaram **fora dos dois grupos** da cura: não estão entre os SETE que
> o usuário mediu como inertes e que foram corrigidos, nem entre os CINCO que o usuário
> aprovou pela sensação e cujos bytes viraram dado travado em
> `tests/unit/test_trigger_canon_01.py`. Caíram no vão.
>
> **Grau: BAIXA, e a incerteza é real, não formal.** O critério que os condena é
> a decodificação desta seção, que é ALTA; mas a §4 também registra que os
> modos **não oficiais e legados NÃO validam parâmetros** — foi por isso que
> os cinco presets de `0x26` produziram sensações diferentes por acidente. Um
> `0x22` com os parâmetros de uma vibração pode muito bem estar entregando
> algo que o usuário aprova. **Nada aqui autoriza trocar os bytes sem a mão do usuário no
> gatilho.**
>
> **O ensaio que resolve, e ele é o mesmo de 01/08:** aplicar os dois pela aba
> Gatilhos, com o daemon vivo, e perguntar o que o dedo sente. Se
> `weapon()` não resistir e `vibration()` não pulsar, é a mesma classe de
> defeito já curada; se o usuário gostar do que sente, o nome é que está errado, e
> a decisão em 01/08 já disse qual vence — os dois nomes estão certos, porque
> é essa a sensação de usar cada um.

> **NOTA DATADA — 08/10/2026: a Metralhadora saiu da tabela de 01/08.** Os bytes
> aprovados (`26 00 09 03 03 32 08`) tinham a frequência em zero, e o `0x26` lê o
> bloco com máscara de zonas, força em 3 bits e frequência no byte 9: o que se
> sentia era o toque de entrada na zona, não a batida. Por escolha na revisão
> dos desenhos (opção b), a Metralhadora passou a mandar a vibração oficial com
> quatro ajustes: `26 FC 03 C0 B6 6D 1B 00 00 28 00` nos padrões (zonas 2 a 9, força
> 4, 40 por segundo). A Arma automática e a Vibração não mudaram. Falta a prova com a
> mão no gatilho.

> **NOTA DATADA — 08/10/2026: `weapon()` saiu do `0x06`.** O `weapon()` (e o `pulse_b()`, que
> mandava o mesmo bloco) agora manda a arma oficial `0x25`: `25 24 00 05` nos padrões, com os
> bits do início e do fim na máscara e a força menos um em 3 bits. O `0x06` é a vibração simples
> (frequência, amplitude, posição), não a arma. O `vibration()` ficou como estava. **Grau: ALTA
> para o byte** (Nielk1 e Microsoft concordam), **BAIXA para a sensação**: falta a prova com a mão no
> gatilho, às cegas, cabo e rádio.

> **NOTA DATADA — 08/10/2026: o arco e o galope.** O `pulse_a()` manda o arco do firmware (`0x22`):
> `22 84 00 2D` nos padrões, com a máscara das duas zonas nos bytes 1-2 (o fim vai até a zona 8; a 9 é do
> galope) e, nos bytes 3-4, a força menos um e o estalo menos um deslocado três bits. O `0x22` e o `0x23` vivem no firmware mas a Sony não os oferece, e
> **não mexem no estado do gatilho** do relatório de entrada (só os modos oficiais mexem). O Arco e o Galope
> da aba seguem com os bytes de 01/08 (`26 01 07 C0 E0` e `26 00 09 07 07 0A`) até a sessão às cegas; neste
> layout a frequência do Galope cai nos bytes de amplitude e é inerte. **Grau: BAIXA para a sensação.**

### Leitura de estado do gatilho

O **nibble alto** do byte de status de cada gatilho, no report de entrada, diz
o que o gatilho está sentindo. A Apple expõe os mesmos estados com nome:
`feedbackNoLoad`, `feedbackLoadApplied`, `weaponReady`, `weaponFiring`,
`weaponFired`, `vibrationIsVibrating`, mais a posição do braço.

> **NOTA DATADA — 08/10/2026: o produto passou a ler o nibble.** O leitor físico
> (`core/physical_report_reader.py`) lê o nibble alto de `trigger_right_status`
> (byte 41 do struct) e de `trigger_left_status` (byte 42), pelo mesmo `_struct_base`
> dos outros bytes: no cabo (`0x01`, base 1) são o report[42] e o [43]; no rádio
> (`0x31`, base 2, com o CRC e sem o bit de áudio) são o [43] e o [44]. Conta a borda
> do estado 2 da arma oficial («disparou»), com o instante, e avisa um ouvinte. É
> só leitura. **Só os modos oficiais mexem no nibble:** a arma (`0x25`) vai de 0
> (antes do início) a 1 (dentro) e 2 (depois), a vibração (`0x26`) de 0 a 1; o arco
> (`0x22`) e o galope (`0x23`) não mudam nada, e o Arco e o Galope da aba não dizem
> «disparou». **Grau: MÉDIA para o endereço, BAIXA para o valor.** O endereço vem de quatro implementações de terceiros que concordam (o mapa guarda as fontes); o que o teste prova é a leitura de relatórios sintéticos, nos dois transportes. **Falta medir no aparelho:** aplicar uma arma oficial num controle e imprimir o nibble a cada mudança, cabo e rádio.

---

## 5. Sensores, touchpad e luzes — confirmações

**IMU — ALTA.** `8192` LSB/g (±4 g) e `1024` LSB/(°/s) (±2048 °/s). Calibração
no feature report `0x05`, 41 bytes, **imutável por unidade** — cachear por MAC
está certo.

> **Contraste obrigatório, acrescentado em 11/08/2026 — estas escalas são
> SÓ do DualSense.** O Pro Controller usa `4096` LSB/g (±8 g) e `14,247`
> LSB/(°/s) (±2000 °/s), medidos no driver desta máquina e registrados na
> [canônica dos externos](externos-referencia-canonica.md), seção 3.5. Quem
> comparar eixos das duas linhagens sem converter erra por **2×** no
> acelerômetro e por cerca de **14×** no giroscópio. GRAU: ALTA.

### As taxas de relatório — o que o APARELHO entrega, medido em 11/08/2026

**Grau: MEDIDO AQUI.** Antes do número, o que o driver impõe: **nada**. Ele não
pede taxa nenhuma ao DualSense, nem por cabo nem por rádio — não há campo,
função nem default no fonte desta máquina. O contraste dentro do mesmo arquivo
é a prova:
o **DualShock 4** tem `bt_poll_interval` na struct
(`assets/dkms/hid-playstation/hid-playstation.c:504-505`, dentro de
`struct dualshock4` de `:462`), um `dualshock4_set_bt_poll_interval` (`:2873`)
e um default aplicado na probe (`:3022`); a `struct dualsense` de `:233` **não
tem equivalente de nada disso**. O que chega é o que o aparelho e o transporte
decidem, e foi isso que se mediu.

**Os métodos, declarados** — dois, independentes, sobre o nó evdev
`Motion Sensors`, que emite `MSC_TIMESTAMP` a cada report:

1. **relógio do host** — contagem de `SYN_REPORT` sobre tempo de parede;
2. **relógio do controle** — média das diferenças de `MSC_TIMESTAMP`, que o
   driver deriva do `sensor_timestamp` do próprio aparelho. Esta **não depende
   do agendamento do host**.

**O cabo: 250,0 Hz exatos**, e três fontes independentes concordam.

| o que diz | quem diz |
|---|---|
| **250,0 Hz** (4,00 ms; 2501 reports em 10,000 s) | relógio do host |
| **250,0 Hz** (delta médio 4000,3 us) | relógio do controle |
| **250 Hz** previstos: `bInterval = 6` nos dois endpoints de interrupção, e em High Speed o intervalo de serviço é `2^5 × 125 us = 4000 us` | o descritor USB |

A terceira nem é medição: é o intervalo de serviço que o endpoint **declara**.
**Os 250 Hz do cabo estão fechados.**

**O rádio: variável, em rajadas, e nunca 1000 Hz.** Cinco janelas de 8 a 10 s,
mesmo controle, parado sobre a mesa, e os dois métodos por janela (o traço é
janela em que aquele método não foi colhido):

| janela | relógio do host | relógio do controle |
|---|---|---|
| 1 (10 s) | 363,3 Hz | — |
| 2 (10 s) | — | 239,9 Hz |
| 3 (8 s) | 334,1 Hz | 392,4 Hz |
| 4 (8 s) | 55,4 Hz | 38,3 Hz |
| 5 (8 s) | 69,7 Hz | 48,5 Hz |

**O rádio não tem taxa típica.** A média sustentada mais alta foi ~392 Hz e a
mais baixa ~38 Hz, no mesmo controle, entre janelas consecutivas, sem que nada
mudasse. E o fluxo é **em rajadas**: o p05 do intervalo é teimosamente 1255 us
(~797 Hz **instantâneos**) enquanto o p95 chega a 187 ms — dentro da rajada o
controle é rápido, e o que varia é o silêncio entre rajadas. Quem citar um
número só para o rádio está citando **uma janela**, não o transporte.

**Os 1000 Hz que o SDL declara para Bluetooth não aparecem em janela nenhuma**,
nem como média nem como mediana.

A medição completa, com as cinco janelas e as medianas, está em
[o driver `hid-playstation` por dentro](driver-hid-playstation.md), seção 6.

**O que o SDL declara ao jogo — MEDIDO em 02/11/2026** (a Forja, sobre a SDL3
3.4.14 que a Steam distribui): DualSense por USB 250 Hz, por Bluetooth 1000 Hz, e
**Edge por USB 1000 Hz**. O gamepad virtual deste projeto se declara **Edge**
(`VPAD_PRODUCT = PID_DUALSENSE_EDGE`, o `0x0DF2` do dono, `integrations/uhid_gamepad.py:127`), e o jogo vê 1000 Hz
declarados.

**O que o pad virtual entrega — desde 03/11/2026, toda amostra do físico.** Pelo
cabo, 250 Hz; pelo rádio, o que o rádio trouxer (as janelas acima: de ~38 a ~392 Hz
sustentados, em rajadas de ~797 Hz). Uma amostra é distinta pelo carimbo do sensor;
a de carimbo ou valor repetido não sai. No gadget USB, o endpoint é de 1 ms
(`ep_81 1ms Interrupt`, lido no sysfs em 02/11) e o report que ele ainda não levou
espera na fila, que não descarta.

**A divergência, como fato:** o declarado (1000 Hz) não é o entregue. O jogo que
integra a velocidade angular pelo carimbo do sensor não sente; o que integra pela
taxa declarada sente a escala errada. Trocar a máscara do pad não é desta medição.

> **NOTA DATADA — 03/11/2026: o teto de 250 Hz saiu.** O reader emitia numa grade
> de 4 ms (`MOTION_EMIT_MAX_HZ = 250.0`, de 13/08, mantido em 19/08 pelo preço de
> ~3.200 escritas/s com quatro pads em co-op), e a janela que chegava antes do prazo
> sobrescrevia a guardada: numa rajada de k reports em 4 ms, só o primeiro chegava.
> A Forja mediu na partida de 02/11, os quatro físicos pelo rádio: P1 com 247,0 Hz
> no jogo e P2 com 178,1 Hz, os dois com o relógio do controle concordando. O que
> faltava eram amostras, não tempo. O reader agora conta as pontas por peça
> (`lidos`, `pulados_no_ar`, `duplicados`, `entregues`): uma linha
> `motion_reader_amostras_da_sessao` no diário ao fim de cada sessão de jogo, e
> `motion_amostras` no `state_full`. O custo em CPU com quatro peças segue a medir
> no aparelho.

> **NOTA DATADA — 11/08/2026: o método é metade do ensaio, e ele custou um
> alarme falso inteiro.**
>
> A metade do SDL só vale medida contra a **SDL3 que a Steam distribui**,
> que é a biblioteca que os jogos usam — **nunca** contra a `libSDL2` do
> sistema. Medir contra a biblioteca errada já produziu, neste projeto, um alarme
> falso inteiro (é a armadilha do topo desta página). A medida de 02/11/2026 veio
> de lá (SDL3 3.4.14).
>
> **A taxa do giroscópio do Edge é uma divergência registrada, não um trabalho
> em curso.** O apelido está registrado em
> divergências nomeadas, que é onde se
> confere o que cada nome desses quer dizer.
>
> **O aparelho vizinho já mostrou que a família de defeito é real:** o Pro
> **declara** 8 ms no comentário do driver, 15 ms no default, e **entrega**
> 11,2 ms — medido três vezes em 07/08, na
> [canônica dos externos](externos-referencia-canonica.md), seção 3.5. É o
> mesmo desenho de defeito, com um segundo aparelho e um número medido. Não é
> prova sobre o DualSense.

**Touchpad — ALTA.** 1920×1080, **2 pontos**, cada um com id e flag de contato
**invertida** (`0x80` = sem dedo). Clique é botão. Confirma o que está em
`core/physical_report_reader.py`.

**O touchpad que a biblioteca do PS5 declara ao jogo não é o do fio — BAIXA.**
A API devolve outra faixa: 1920×943 na AnyPS5
(`boykopovar/AnyPS5@d592d54e11:core/libs/prx/libScePad/Export.cpp:78-80`) ou
1920×950 no shadPS4 (`shadps4/shadPS4@e0a46675:pad.cpp:144-146`, API do PS4). As
duas discordam e nenhuma diz de onde veio. O 1920×1080 do HID acima continua
certo, e o pad virtual do Hefesto é HID: não muda.

**A biblioteca entrega a orientação pronta, e o jogo liga a correção — BAIXA.**
Os nomes `scePadSetTiltCorrectionState` (correção pela gravidade) e
`scePadSetAngularVelocityDeadbandState` (zona morta do giroscópio) estão na
tabela de exportação da AnyPS5
(`boykopovar/AnyPS5@d592d54e11:core/libs/prx/libScePad/Export.cpp:202-225`),
ligáveis por jogo. Os valores do PS5 não aparecem em fonte nenhuma: o filtro que
a AnyPS5 usa é invento do próprio projeto.

**Lightbar — ALTA.** `lightbar_setup` bit1 é literalmente o **fade out**
(confirma a armadilha do keepalive da barra de luz, já conhecida no Hefesto). `led_brightness`
tem 3 níveis.

**O firmware GUARDA a cor entre conexões — MEDIDO AQUI em 12/08/2026.** Ensaio
`lightbar-firmware-guarda-a-cor` (`docs/data/ensaios.csv:48`): um controle voltou
de uma **desconexão completa** exibindo o **magenta** que tinha sido escrito por
`hidraw` cru vários minutos antes, atravessando um `Disconnect` pelo BlueZ e uma
reconexão inteira. Resultado: o azul, jogador 4, em magenta.

**E o firmware guarda a cor SEM REFORÇO NENHUM: 136 s cronometrados — MEDIDO
AQUI em 12/08/2026, à noite.** Ensaio `cor-rota-hidraw-sem-steam-2235`
(`docs/data/ensaios.csv:71`), com o **daemon parado** às 22:34:53 e a **Steam
fechada** — ou seja, sem escritor nenhum na máquina. Magenta (255,0,255) escrito
por report `0x31` nos **dois** controles do rádio às 22:35:02; às 22:37:18 as
duas barras continuavam magenta, **o dobro do prazo de 60 s que o ensaio
pedia**. Resultado: os dois do BT em magenta, iguais, nenhum mudou.

**Uma cor escrita não precisa de keepalive para ficar de pé — QUANDO NÃO HÁ
OUTRO ESCRITOR.** A condição não é detalhe: é o que o ensaio de fato mediu
(daemon parado, Steam fechada), e sem a condição a frase vira prescrição sem prova.
Com escritor concorrente a conta se inverte, e o mesmo arranjo mediu isso: a
Steam repinta na probe (`lightbar-probe-suja-steam`) e a reafirmação passa a ser
justamente o instrumento com que o produto disputa a barra. O que o ensaio
autoriza afirmar é sobre o FIRMWARE, não sobre a política de escrita do produto.
O custo de reafirmar por hábito já foi medido noutro lugar, e ali é real: no
rumble, a reafirmação perpétua **apagava motor alheio** (§2, *Os BITS de
vibração não são porteiro dos BYTES de motor*). O ensaio de controle no mesmo arranjo
(`cor-rota-sysfs-sem-steam-2237`, `ensaios.csv:72`) fecha o par: sem outro
escritor, **as duas rotas obedecem** — as mesmas barras saíram do magenta escrito
por `0x31` e viraram verde escrito por `sysfs`. A rota `sysfs` **não** é rota
morta; o que a derrubava era a disputa na probe, não a rota.

**A consequência muda o que se lê de uma barra apagada:** a barra **não** é o
aparelho esquecendo a cor. É alguém mandando apagar, ou escrevendo preto. A
pergunta certa deixa de ser *"por que o controle perdeu a cor?"* e passa a ser
**quem escreveu, e com que report** — e em 12/08 essa pergunta ganhou um nome
com medição no fio: ver
a pilha do Steam Input, seção 6-bis.

**Os padrões de player LED — FONTE DESTA MÁQUINA.** A tabela sai do driver, em
`assets/dkms/hid-playstation/hid-playstation.c:1895-1901`, e o comentário logo
acima (`:1831-1834`) diz de onde a tabela vem: *"Behavior on the PlayStation 5
console is to center the player id across the LEDs"*.

| jogador | `player_ids[N]` no fonte | valor | as cinco lâmpadas |
|---|---|---:|---|
| P1 | `BIT(2)` | 4 | `--x--` |
| P2 | `BIT(3) \| BIT(1)` | 10 | `-x-x-` |
| P3 | `BIT(4) \| BIT(2) \| BIT(0)` | 21 | `x-x-x` |
| **P4** | `BIT(4) \| BIT(3) \| BIT(1) \| BIT(0)` (`:1840`) | **27** | **`xx-xx`** |
| P5 | `BIT(4) \| BIT(3) \| BIT(2) \| BIT(1) \| BIT(0)` | 31 | `xxxxx` |

**As cinco figuras são palíndromos.** 4, 10, 21, 27 e 31 leem igual nos dois
sentidos, então **não há como errar por orientação** — a pergunta *"a figura
começa pela esquerda ou pela direita?"* não muda nenhuma das cinco, e por isso
é uma pergunta mal formulada. Este parágrafo existe para encerrá-la.

> **NOTA DATADA — 11/08/2026: o P4 já custou quatro leituras por olho, e o
> fonte resolveu em uma. Fica registrado para ninguém repetir o caminho.**
>
> Esta página atribuiu ao jogador 4, até hoje, uma figura que **é de outra
> coisa**: `x-xx-`, byte a byte o `_PLAYER_LED_OVERFLOW` de
> `core/led_control.py:118` — o padrão de *"slot fora da tabela"* (≥9),
> escolhido justamente para **não** se confundir com número de jogador nenhum.
> Alguém trocou os dois. **O código do Hefesto sempre esteve certo**
> (`core/led_control.py:107-116`, com o P4 em `:111`); quem estava errado era
> a página, e o número saiu.
>
> **O custo já pago, que é o motivo desta nota existir:** antes de alguém
> abrir o fonte do driver, houve **quatro tentativas de ler o padrão pelo
> olho**, e as quatro falharam — porque o que se escreveu no aparelho para
> "ver o P4" (`0x02`, `0x08`, `0x05`, `0x01`, `0x10`) são valores que a tabela
> do driver **não produz**. Não se estava olhando o P4; estava-se olhando
> figuras inventadas. Quem for medir player LED por observação escreve `27`,
> ou não está medindo o P4.
>
> **O limite desta resposta, e ele é honesto:** o fonte prova o que o **Linux**
> manda ao aparelho. Não prova o que o **console PS5** desenha — nenhum
> PS5 foi observado aqui, e o comentário do driver diz *"follow a similar
> mapping"*, que é semelhança declarada, não igualdade medida. Para o produto
> isto não muda nada: o que roda na máquina do usuário é o Linux.
>
> **NOTA DATADA — 11/08/2026, ponto 2: o `lightbar_setup` tem DOIS regimes
> neste produto, e esta página não os distingue.**
>
> A frase *"bit1 é o fade out"* é ALTA e continua verdadeira sobre o campo. O
> que falta é o que este projeto faz com ele, e são coisas opostas por
> transporte:
>
> - **fora de supressão (cabo):** o `flag2` sai com setup **e** brilho
>   ligados em TODO report, e o `common[41]` vai sempre zero
>   (`core/backend_pydualsense.py:917`) — escolha deliberada, travada por
>   teste;
> - **sob supressão (rádio):** o bit de setup é **explicitamente limpo**
>   (`core/backend_pydualsense.py:902-907`), porque reengatá-lo em regime
>   trava a exibição no firmware — é o keepalive da barra de luz.
>
> E o perigo registrado, que esta página não carregava: uma
> proposta antiga era usar o `LIGHT_OUT` para *"tomar a barra de
> volta"*. **Testado ao vivo: nenhum efeito.** Quem executasse aquela proposta
> escreveria código para APAGAR a barra achando que a acendia. GRAU: MEDIDO
> AQUI.

### O touchpad são DOIS dedos, e o terceiro não existe — medido em 18/09/2026

**Grau: MEDIDO AQUI**, com os quatro DualSense do usuário no rádio.

O nó evdev `DualSense Wireless Controller Touchpad` declara, nos quatro
controles:

| eixo | faixa |
|---|---|
| `ABS_MT_SLOT` | **0 a 1** — dois dedos, e é o teto do aparelho |
| `ABS_MT_POSITION_X` / `ABS_X` | 0 a 1919 |
| `ABS_MT_POSITION_Y` / `ABS_Y` | 0 a 1079 |
| `ABS_MT_TRACKING_ID` | 0 a 65535 |

O `1920x1080` do payload não é número escolhido: é a faixa que o kernel
declara. E o libinput vê o mesmo nó como touchpad de notebook —
`Capabilities: pointer gesture`, `Size: 71x51mm`.

**O GESTO DE TRÊS DEDOS NÃO EXISTE, e o de dois faz o trabalho dos dois.**
O usuário levantou a pergunta com a mão no aparelho — três dedos dariam zoom e
dois rolariam a tela, então o touchpad leria multitoque —
e 45 s de gesto contra `libinput debug-events` devolveram:

| evento do libinput | quantos | dedos |
|---|---|---|
| `POINTER_SCROLL_FINGER` (rolagem) | 922 | 2 |
| `GESTURE_PINCH_BEGIN`/`_UPDATE`/`_END` (zoom) | 8 pinças | **2** |
| `GESTURE_SWIPE_*` (o gesto de 3+ dedos) | **0** | — |

O zoom feito com três dedos funciona porque a **pinça só precisa de dois**: o
libinput pega os dois primeiros contatos e o terceiro nunca chega ao kernel.
Quem escrever gesto de três dedos para este aparelho escreve código morto.

**O QUE ISSO CUSTOU AO PRODUTO, e é a lição que fica:** até esta data o
`TouchpadReader` lia `ABS_X`/`ABS_Y`/`BTN_TOUCH` — o caminho **single-touch**
que o kernel emula para o contato principal —, e o segundo dedo morria ali.
O daemon publicava um ponto, e a aba Controles desenhava um ponto. *O desenho
não estava errado: ele era fiel a um payload pobre.* A cura foi ler os slots, e a cura tem uma regra dentro: **o caminho single-touch de um
nó multitouch é um resumo, não o dado** — quem precisa dos dedos pede os
slots.

---

## 6. O que o report de ENTRADA carrega — e o byte que este projeto esquece

| off | campo |
|---|---|
| 0-5 | sticks e gatilhos analógicos |
| 6 | `ucCounter` |
| 7-10 | botões e hat |
| 15-20 | giroscópio |
| 21-26 | acelerômetro |
| 27-30 | `sensor_timestamp` (unidade 0,33 µs) — é o `dt` que o SDL integra |
| 32-35, 36-39 | os dois pontos de toque |
| 52 | `ucBatteryLevel` (`nibble*10+5`) |
| **53** | **`status[1]`: bit0 `HP_DETECT`, bit1 `MIC_DETECT`, bit2 `MIC_MUTE`** |

ATENÇÃO: **O gamepad virtual deste projeto nunca escreve o byte 53** — ele sai sempre
`0x00`. Consequência: o vpad anuncia **"fone e microfone sempre plugados"**, que
é o pior default possível justamente para o caso do alto-falante. Estava aberto.

> **NOTA DATADA — 11/08/2026: o parágrafo acima está errado DUAS VEZES, e o
> título desta seção envelheceu com ele.**
>
> **(1) O byte 53 é escrito hoje.** Isso foi curado em 09/08/2026,
> e o caminho inteiro existe:
>
> | etapa | onde | grau |
> |---|---|---|
> | lê o byte 53 do report cru do físico | `core/physical_report_reader.py:327` (`extract_jack_status`), offset (`JACK_STATUS_OFFSET`) em `:54` | **ALTA** — lido no código |
> | entrega ao vpad na borda | `core/physical_report_reader.py:955-990` (`_observe_jack`) | **ALTA** |
> | o vpad espelha, mascarado nos três bits conhecidos | `integrations/uhid_gamepad.py:1383` (`forward_jack`), com `_STATUS1_BITS_CONHECIDOS = 0x07` em `:297` | **ALTA** |
> | o byte sai no report do vpad | `integrations/uhid_gamepad.py:1352 (`_STATUS1_OFFSET`)`, offset `_STATUS1_OFFSET = 53` em `:294 (`_STATUS1_OFFSET`)` | **ALTA** |
>
> **(2) A conclusão estava INVERTIDA — e este é o erro mais perigoso dos
> dois**, porque sobreviveria mesmo se a cura nunca tivesse sido feita. Os bits
> são de **detecção**: `HP_DETECT` **ligado** significa *"há fone"*. Com o byte
> em `0x00`, o vpad não anunciava *"fone e microfone sempre plugados"* —
> anunciava **"nada plugado"**, que é o oposto. O código diz isso com todas as
> letras em `integrations/uhid_gamepad.py:240-242`: *"O valor neutro do byte
> 53: nada plugado, nada mudo (...) é honesto, porque 'não sei' e 'não há'
> levam o jogo à mesma decisão (usar o alto-falante do controle)"*.
>
> Ou seja: o default de antes era o **melhor** possível para o caso do
> alto-falante, e não o pior. Quem lesse o parágrafo original e fosse
> "consertar" o default inverteria um byte que já estava certo.
>
> **(3) O título da seção** — *"e o byte que este projeto esquece"* — deixou
> de descrever a árvore em 09/08. Fica como está, porque decisão medida não se
> apaga, mas o byte não é mais esquecido.
>
> **NOTA DATADA — 11/08/2026: o byte 52 da tabela acima está INCOMPLETO.**
>
> A linha diz `ucBatteryLevel` (`nibble*10+5`), e isso descreve só o **nibble
> baixo**. O **nibble alto é o estado de carga**: o driver desta máquina parte
> o byte em dois campos nomeados —
> `assets/dkms/hid-playstation/hid-playstation.c:196-197`,
> `DS_STATUS0_BATTERY_CAPACITY` = `GENMASK(3, 0)` e `DS_STATUS0_CHARGING` =
> `GENMASK(7, 4)` — e o código do Hefesto o decodifica em cinco casos
> (`core/physical_report_reader.py:361-396`, `decodificar_bateria`):
>
> | nibble alto | significa | o que esta árvore faz |
> |---|---|---|
> | `0x0` | descarregando | `(nível*10+5, carregando=False)` |
> | `0x1` | carregando | `(nível*10+5, carregando=True)` |
> | `0x2` | cheio | `(100, carregando=True)` — o campo do vpad só sabe dizer dois estados |
> | `0xa`, `0xb`, `0xf` | erro de temperatura / carga | `(None, False)` = **"não sei"**, que não dispara alerta |
>
> A escala **não é percentual**: são **11 níveis** (5, 15, ..., 95, 100) num
> nibble. E este byte também é espelhado ao vpad desde 09/08
> (`integrations/uhid_gamepad.py:1394` `forward_battery`, saindo em `:1377 (`forward_battery`)`,
> offset `_STATUS_OFFSET = 52` em `:254`) — a mesma leva do byte 53.
>
> **Grau: FONTE DESTA MÁQUINA** — o `switch` de `charging_status` dentro de
> `dualsense_parse_report` está em
> `assets/dkms/hid-playstation/hid-playstation.c:1786-1812`, com o
> `min(battery_data * 10 + 5, 100)` em `:1792` e `:1796`, e o código do Hefesto
> aplica a mesma conta nos dois sentidos. **O grau não é mais herdado de "o
> kernel 6.18 faz assim":** é o fonte que compilou o módulo carregado agora, com
> a linha na mão. **Não medido:** o que o **jogo** faz com o número — nenhum
> jogo foi observado lendo bateria do vpad.

---

## 7. O que um DualSense virtual precisa cumprir — checklist

Derivada do que o SDL exige no probe e do que os jogos procuram. **ALTA.**

**Identidade**
1. VID `0x054C`, PID reconhecido pela camada-alvo
2. `BUS_USB`, descriptor **sem** o item `85 31` (que é o de Bluetooth)
3. Report de entrada `0x01` de **exatamente 64 bytes** — o SDL usa `size == 64`
   para decidir "é USB, modo enhanced"
4. Nome do device HID contendo **"Wireless Controller"** — jogos casam por essa
   substring
5. `/dev/hidraw` acessível pelo usuário da sessão
6. MAC único por instância

**Feature reports**
7. `0x09` com ≥ 7 bytes, MAC nos bytes 1-6
8. `0x20` com ≥ 46 bytes, versão nos bytes 44-45
9. `0x05` com 41 bytes de calibração **daquela unidade**

> **Acrescentado em 11/08/2026 — as TRÊS sementes de CRC-32, não uma.** Esta
> página só documentava a de saída. O mesmo CRC vale nos três sentidos, com
> semente diferente em cada um, e por Bluetooth **o feature report também é
> assinado** — os 4 últimos bytes do `0x05` lido de um físico BT são CRC, não
> calibração. Quem os tratar como dado corrompe a calibração daquela unidade.
>
> | sentido | semente | onde |
> |---|---|---|
> | saída (`HIDP DATA\|OUTPUT`) | `0xA2` | `BT_CRC_SEED` em `core/ds_output_report.py:48` |
> | entrada (`HIDP DATA\|INPUT`) | `0xA1` | `BT_INPUT_CRC_SEED` em `core/ds_output_report.py:50` |
> | feature (`GET_REPORT` por BT) | `0xA3` | `BT_FEATURE_CRC_SEED` em `core/ds_output_report.py:51` |
>
> GRAU: **ALTA** (`ps_check_crc32` do `hid-playstation`; as três estão em uso
> nesta árvore). As sementes são **compartilhadas com o DualShock 4** — ver a
> [canônica dos externos](externos-referencia-canonica.md).

**Saída honrada**
10. Rumble nos bytes 2-3; **a parada do SDL vem com `valid_flag0 == 0` e
    motores zerados** — ver §8
11. Gatilhos nos blocos de 11 bytes, com os bits `0x04`/`0x08`
12. Lightbar, brilho e player LEDs com seus flags
13. Áudio: os sete campos da §2

**Áudio (alto-falante e haptics)**
14. Um device de áudio de **4 canais** associado ao controle
15. Casado por nome ("Wireless Controller") ou por ContainerId
16. **Não suspenso** quando o jogo enumera — o Wine não enumera sink suspenso
17. Só USB

> **Acrescentado em 15/08/2026 — o item 17 ganhou medição, e a medição é estreita de
> propósito.** Com quatro DualSense na mesa, dois no cabo e dois no rádio,
> `/proc/asound/cards` mostrou **duas** placas USB Audio: **exatamente os dois do
> cabo**. Os dois do rádio não expõem placa nenhuma. **GRAU: MEDIDO NO
> APARELHO.**
>
> **O que isto autoriza dizer:** que a **placa de áudio de 4 canais** — o
> caminho por classe USB Audio, que é do que o item 17 fala — não existe por
> rádio. **O que isto NÃO autoriza dizer:** que o aparelho não recebe som por
> rádio. São coisas diferentes, e a diferença é o assunto inteiro de *"Os
> reports de saída por transporte"*, acima do §3: o caminho por rádio, se
> existir, é **HID**, não classe de áudio, e ele não apareceria em
> `/proc/asound/cards` de jeito nenhum.

---

## 8. A causa-raiz do rumble preso — achado de 01/08

O `integrations/uhid_gamepad.py` traz um comentário: *"Isto é MITIGAÇÃO, não a
cura. A cura seria descobrir por que o stop se perde"*.

**A cura foi encontrada.** No SDL, `RumbleJoystick(0, 0)` zera os motores e
chama `UpdateEffects`. Lá dentro:

```c
if (ctx->rumble_left || ctx->rumble_right) {
    effects.ucEnableBits1 |= 0x02;   /* desliga haptics de áudio */
} else {
    /* deixar os bits desligados restaura os haptics de áudio */
}
```

⇒ **Na parada, o SDL emite um report com `valid_flag0 == 0x00` e motores
zerados.** O filtro deste projeto (`if not body[flag0] & 0x03: return`) descarta
**exatamente** esse report. É a receita do "tremendo sem parar".

O filtro está certo pelo motivo certo (report de gatilho traz motores zerados).
O discriminador que separa os dois casos é limpo:

- **parada do SDL:** `valid_flag0 == 0` **e** `valid_flag1 == 0` **e** motores
  zerados;
- **report de gatilho:** `valid_flag0 & 0x0C ≠ 0`;
- **report de lightbar/player:** `valid_flag1 & 0x14 ≠ 0`.

> **NOTA DATADA — 12/08/2026: por que a parada do SDL funciona no APARELHO, e o
> que isso explica.** O achado do §2 (*os bits de vibração não são porteiro dos
> bytes de motor*) fecha esta seção pelo outro lado: um report com
> `valid_flag0 == 0` e motores zerados **para o motor de verdade** no DualSense
> físico, e é por isso que o SDL pode desligar a vibração assim. Quem descartava
> aquele report era o **nosso** parser de vpad, não o firmware.
>
> **GRAU: MEDIDO AQUI** para o mecanismo (§2, ensaio
> `keepalive-premissa-troca-de-lado`); **INFERIDO** para a atribuição de
> intenção ao SDL — ninguém aqui perguntou aos autores dele por que a parada tem
> essa forma. A hipótese explica o que **já** funcionava, que é a regra do projeto: a parada do SDL sempre funcionou no controle físico, e agora se sabe por
> quê.

> **NOTA DATADA — 03/11/2026: a rede do relógio saiu.** Além da parada do SDL, o
> vpad zerava o motor depois de 3 s sem pedido novo, e isso cortava a vibração que o
> jogo vivo segura sem repetir: sete cortes em uma hora de jogo em 02/11, todos aos
> 3,0 s, seis com o motor fraco `(40, 0)`. Desde 03/11 o tempo não decide: o vpad só
> solta o motor quando ninguém mais lê o pad (nenhum descritor aberto no nó dele, ou só
> processos zumbis ou parados) por duas consultas seguidas ao `/proc`, feitas fora da
> bomba, e o diário diz `uhid_rumble_do_jogo_morto` com o motivo. O `UHID_CLOSE`, o
> `UHID_STOP` e a parada do SDL continuam soltando na hora.
>
> **GRAU: MEDIDO AQUI** para os cortes (o diário de 02/11); o teste é
> `tests/unit/test_o_rumble_que_o_jogo_segura_nao_expira_em_tres_segundos.py`.

---

## Os feature reports — o censo dos dezessete, lido nos quatro em 15/08/2026

Até 14/08/2026 esta página descrevia **três** feature reports (`0x05`, `0x09` e
`0x20`), que são os três que o driver conhece, e o índice daquele dia registrava
como pendente *"catorze reports que o aparelho declara e ninguém leu"*.

**Essa linha caducou em 15/08/2026:** os **dezessete** que o descritor declara
foram lidos, **nos quatro** DualSense do usuário, **por rádio**, com retry e com
validação de id. O que segue é o resultado, e nenhum byte foi escrito em
controle nenhum para obtê-lo.

> **ESCOPO, medido na troca de braços de 15/08/2026, 19h — e é o que impede de
> citar "dezessete" como número do aparelho.** O **descritor é do TRANSPORTE**,
> não da unidade: **o rádio declara 17, o cabo declara 22, a união é 24**, e
> **nenhum conjunto é subconjunto do outro**. Sete só existem no cabo (`0x0a`,
> `0x0c`, `0x21`, `0x84`, `0x85`, `0xa0`, `0xe0`) e dois só no rádio (`0xf6`,
> `0xf7`). Isso foi medido com os **mesmos quatro aparelhos** nos **dois**
> braços: as duas listas são as mesmas antes e depois da troca. **Não existe "a
> lista dos feature reports do DualSense" — existe uma por transporte.** E dos
> sete exclusivos do cabo, **cinco devolvem `EPIPE`** na leitura (`0x0a`,
> `0x0c`, `0x21`, `0x84`, `0xa0`): o descritor promete, o firmware não entrega.
> Ver
> A TROCA DE BRAÇOS.

### O instrumento, declarado — porque instrumento mente mais que produto

- **Transporte:** Bluetooth nos quatro. Os quatro tinham sido re-pareados do zero
  no mesmo dia, depois de reset de fábrica.
- **Caminho:** `GET_FEATURE` no nó `/dev/hidrawN` de cada unidade. **Sem SDL,
  sem `pydualsense`, sem `dualsensectl` no meio** — o que se lê é o que o
  aparelho devolve.
- **Tamanho do buffer:** o declarado pelo **próprio `report_descriptor` daquela
  unidade**, extraído por leitura do descritor. Não é chute, e não é constante
  copiada de outro projeto. É por isso que a coluna de tamanho abaixo é dado, e
  não literatura.
- **Daemon:** **leitura** pode conviver com o daemon vivo — cada `fd` tem a
  própria fila de entrada. **Escrita, não:** quem for escrever para o daemon ou
  passa pelo broker, sob pena de virar um segundo dono do nó.

### Os dezessete IDs, com o tamanho que o descritor declara

O tamanho é **payload + 1 byte de id**, que é como o `hidraw` conta.

| id | tamanho | o que trouxe nos quatro, em 15/08/2026 |
|---|---|---|
| `0x05` | 41 | calibração da IMU, pura. **Per-unidade** — é o que esta página já mandava cachear por MAC (§5) |
| `0x08` | 48 | **todo zero**, byte a byte, e **idêntico nos quatro** |
| `0x09` | 20 | MAC da unidade, `08 25 00`, e o MAC do host pareado. Constante |
| `0x0b` | 42 | MAC da unidade mais a lista de pareamento |
| `0x20` | 64 | metadata de firmware — o layout byte a byte está abaixo |
| `0x22` | 64 | **o layout muda por série de software** — ver a nota abaixo |
| `0x80` | 64 | zeros/constantes, **idêntico nos quatro**, *sem comando prévio* |
| `0x81` | 64 | idem |
| `0x82` | 10 | idem |
| `0x83` | 64 | idem |
| `0xf0` | 64 | idem |
| `0xf1` | 64 | idem |
| `0xf2` | 16 | idem |
| `0xf4` | 64 | idem — **é o canal de dados de firmware**; ler é inócuo, escrever não |
| `0xf5` | 8 | idem — **é o canal de status de firmware** |
| `0xf6` | 547 | **vazio**: só o byte de id não é zero |
| `0xf7` | 8 | zeros/constantes, idêntico nos quatro |

**GRAU: MEDIDO AQUI** para tudo nesta tabela.

**A linha que mais ensina é a dos `0x80`-`0x83` e `0xf0`-`0xf7`:** lidos **sem
comando prévio**, eles devolvem a mesma coisa nos quatro aparelhos.

**O que está medido é o vazio, e nada além dele.** Esta seção chegou a escrever
que *"não é que não carreguem nada — é que esta família responde ao que foi
pedido antes"*, e a frase foi **enfraquecida em 15/08/2026**, no mesmo dia:
resultado nulo é compatível com as duas leituras — *"responde só depois de um
pedido"* e *"não responde nunca"* devolvem o mesmo buffer de zeros. A leitura
de *"responde ao que foi pedido antes"* vem do **caminho da cor**, mais abaixo,
que este projeto marca como **CAMINHO IDENTIFICADO, NÃO MEDIDO por nós** — ele é a
razão de a suspeita existir, e não pode ser a prova. Quem quiser decidir
faz o par: escreve, lê, e compara com a leitura sem escrita.

**O `0x22` não é código de cor.** Nos dois aparelhos com `sw_series = 11` o
offset 45-51 traz ASCII legível (`AP4Y490` e `AP51877`); nos outros dois, no
mesmo offset, há binário. **O que muda é a série de software, não a cor** — dois
controles de cores diferentes com a mesma série trazem o mesmo formato.

**O CRC confere, e é a prova de que os dados são reais.** Nos 12 reports
capturados com CRC (`0x09`, `0x20` e `0x22` dos quatro), o CRC-32 de semente
`0xA3` — a semente de feature por Bluetooth da tabela do §7 — bate. Um dado que
fecha o CRC não é lixo de buffer.

### O layout REAL do feature `0x20` — 64 bytes, byte a byte

**GRAU: ALTA.** Conferido contra o driver **e** contra quatro capturas
independentes que concordam. Substitui o desenho que estava em
[`firmware-dualsense-2026-04-survey.md`](https://github.com/Hefesto-Team/hefesto-dualsense4unix/blob/c0d5ee7b0f/docs/research/firmware-dualsense-2026-04-survey.md),
que **estava na ordem errada e tipava dois `uint16_t` como `uint8_t`** — quem
implementou por aquele desenho entre abril e 15/08/2026 leu lixo com convicção.

| offset | tamanho | campo | o que é |
|---|---|---|---|
| 0 | 1 | `report_id` | `0x20`. **Validar** — ver a regra de rádio abaixo |
| 1 | 11 | `build_date[11]` | ASCII, ex. `Jul  4 2025` |
| 12 | 8 | `build_time[8]` | ASCII, ex. `10:10:32` |
| 20 | 2 | `fw_type` (`uint16`) | tipo de firmware |
| 22 | 2 | `sw_series` (`uint16`) | série de software — é o campo que muda o layout do `0x22` |
| 24 | 4 | `hardware_info` (`uint32`) | a revisão de placa; ver a nota do `hardware_version` abaixo |
| 28 | 4 | `firmware_version` (`uint32`) | `0xAABBCCCC` = AA.BB.CCCC |
| 32 | 12 | `device_info[12]` | **difere por unidade e ninguém no mundo decifrou** — ver abaixo |
| 44 | 2 | `update_version` (`uint16`) | ex. `0x0630`. É a "versão nos bytes 44-45" do checklist do §7 |
| 46 | 2 | `update_image_info` (`uint16`) | 2 bytes, forçados pela aritmética do total de 64 |
| 48 | 4 | `sbl` (`uint32`) | versão do *secondary bootloader* |
| 52 | 4 | `venom` (`uint32`) | versão de subprocessador |
| 56 | 4 | `spider` (`uint32`) | versão de subprocessador |
| 60 | 4 | `crc32` | CRC-32, semente `0xA3` por Bluetooth (§7) |

Os offsets fecham 64 bytes exatos, sem buraco e sem sobreposição — e essa
aritmética é parte da conferência.

**`device_info[12]`, offsets 32 a 43: difere por unidade, e não se sabe o que
é.** O `dualsensectl` traz o `printf` desses bytes **comentado desde 2023**,
justamente porque ninguém decifrou. **GRAU: MEDIDO AQUI** para *"difere por
unidade"* (quatro unidades, quatro valores); **NADA** para o significado.
Quem for atrás da cor por aqui: é um candidato, não uma resposta.

### A regra de leitura por rádio — retry e validação de id

**GRAU: MEDIDO AQUI, 15/08/2026.** Esta é a parte que mais custou, e a parte derruba
uma hipótese que já esteve escrita neste projeto.

**O tamanho do buffer não era o problema. O transporte era.** Por rádio o
`GET_REPORT` sai pelo canal de controle L2CAP e bate no `REPORT_REQ_TIMEOUT` de
**3 s** do BlueZ. Cada falha custa **3,2 a 3,7 s** de relógio de parede — e essa
assinatura de tempo é o que identifica o caso: se a leitura demorou três
segundos e voltou vazia, foi timeout de transporte, **não** é feature ausente.

> **SUBSTITUIÇÃO DE FATO — 15/08/2026, 19h.** Esta seção deixava entender que
> 3,2-3,7 s era o **custo de ler por rádio**. É o custo **da falha**, e a falha
> é a exceção. **Medido com os mesmos quatro aparelhos nos dois braços, 78
> leituras: o cabo custa 0,21 s por leitura (`min = max = 0,21` em 44 leituras de cabo)
> e o rádio custa 0,01-0,02 s — o rádio é ~20× MAIS RÁPIDO que o cabo para ler
> feature.** Somando as 24 leituras da corrida das 17h32, são **102 leituras sem
> um único retry**, e o 0,21 s do cabo **reproduz nas duas corridas com pares de
> unidades diferentes no fio**. O timeout de 3 s **existe** e foi observado na manhã do
> mesmo dia; o que caiu é que ele seja o regime normal. **O retry é seguro de
> vida, não pedágio** — a regra 1 abaixo fica inteira, e o `feature_retries` do
> DKMS desta árvore continua justificado. Quem **orçar** 3 s por leitura desenha
> o ensaio em cima de um custo que não existe. A medição e a explicação de como
> a crença nasceu estão em
> A TROCA DE BRAÇOS.

Daí as duas regras, e nenhuma das regras é opcional:

1. **REPETIR.** Dos quatro aparelhos, **dois responderam na primeira tentativa e
   um só respondeu na quinta**. Ler uma vez e concluir *"o aparelho não tem esse
   report"* é a FALÁCIA DO PERFIL AUSENTE com nome e endereço. É a mesma medição
   que já justifica o `feature_retries` do DKMS desta árvore.
2. **VALIDAR `buf[0] == report_id`.** Um dos quatro devolveu um report com id
   `0x80` **no lugar do `0x20` pedido**. Não é erro do aparelho nem buffer
   corrompido: é **resposta trocada**, e o id está lá para ser conferido. Quem
   não confere parseia o report errado com o layout certo e escreve o número
   errado na documentação — com convicção, porque o tamanho bate.

### O caminho da cor do plástico — MEDIDO NOS DOIS TRANSPORTES

**GRAU: ALTA, MEDIDO NOS ENSAIOS em 27/08/2026**, no cabo e no rádio, com o
serial saindo dos dois. Foi `identificado-em-fonte-externa` de 15/08 até 27/08;
o achado original do Hefesto é de **10/08/2026**, e ficou enterrado num
transcrito de sessão — este parágrafo existe para que isso não se repita.

O colorway de fábrica está no **serial impresso na traseira**, de 17 caracteres,
nos **caracteres 5 e 6** (índices 4 e 5). O serial não é campo de leitura livre:
sai por um comando da família de fábrica.

```
SET_FEATURE 0x80, payload [0x01, 0x13]        (base = 1, num = 19)
GET_FEATURE 0x81 -> 64 bytes
    buf[1] == 1  e  buf[2] == 19  e  buf[3] == 2     (senão é erro, não dado)
    buf[4..20]  = 17 caracteres ASCII = o serial impresso na traseira
    cor = serial[4:6]
```

| código | colorway | | código | colorway |
|---|---|---|---|---|
| `00` | White | | `07` | Volcanic Red |
| `01` | Midnight Black | | `08` | Sterling Silver |
| `02` | Cosmic Red | | `09` | Cobalt Blue |
| `03` | Nova Pink | | `10` | Chroma Teal |
| `04` | Galactic Purple | | `11` | Chroma Indigo |
| `05` | Starlight Blue | | `12` | Chroma Pearl |
| `06` | Grey Camouflage | | `30` | 30th Anniversary |

Mais os códigos `Z1` a `ZB`, que são edições especiais.

**ESTA TABELA ESTÁ INCOMPLETA, e a contagem é de 29/08/2026:** a tabela cobre 21
códigos, e a fonte da verdade das cores do Hefesto — `docs/data/cores-do-dualsense.csv`
— conhece **31** (30/11/2026). Faltam aqui `13` HyperPop Techno Red, `14`
HyperPop Remix Green, `15` HyperPop Rhythm Blue, `Z5` Monster Hunter Wilds, `Z7`
Ghost of Yōtei Gold, `Z8` Ghost of Yōtei Black, `ZC` Astro Bot Joyful, `ZD`
Marathon, `ZE` Genshin Impact e `ZF` 007 First Light. **`ZC` não é Ghost of
Yōtei**, como o dualshock-tools diz: os seriais publicados com `ZC` são do Astro
Bot Joyful (a procedência de cada código está no cabeçalho do CSV). O PRODUTO
NÃO TEM MAIS ESSA LACUNA desde 25/09/2026:
`integrations/cor_do_plastico.TABELA` é LIDA do CSV, com todos, e um código que
nem o CSV conhece sai com o nome do modelo pelo PID («DualSense» ou «DualSense
Edge»). **Não copie esta tabela para lugar nenhum:** o dono do dado é o CSV.

**O DualSense Edge (`054C:0DF2`) recebe o MESMO pedido desde 25/09/2026, e isso
não foi medido num Edge de verdade** — nenhum foi usado nos ensaios. A tradução
do código é a do DualSense (as três fontes acima não separam os dois), e um Edge
que recusar, não responder ou devolver um código fora do CSV sai com o nome
«DualSense Edge», sem cor. O primeiro Edge que passar pela mesa vira a medição.

**As fontes, e por que o grau não é BAIXA:** `dualshock-tools.github.io`,
`js/controllers/ds5-controller.js:196-226` e `:404-414`, com o mantenedor
confirmando na issue #210; e **duas implementações independentes que concordam**
(`nsfm/dualsense-ts` e `TechAntohere/Senshi`). Três fontes que fecham entre si é
mais do que esta página costuma exigir para MÉDIA.

**As duas medições de 27/08/2026** (`scripts/ensaios/cor_do_plastico.py`):

| alvo | transporte | serial | código | cor | escrita |
|---|---|---|---|---|---|
| `hidraw7` | cabo | `M65A05…` | `05` | Starlight Blue | aceita |
| `hidraw8` | **rádio** | `F55602…` | `02` | Cosmic Red | **aceita** |

Os dois continuaram sãos: `0x20` igual byte a byte antes e depois, e três
reports de entrada depois da escrita.

**A ressalva que sobra:**

1. **A leitura exige uma ESCRITA** (`SET_FEATURE 0x80`), e escrita em controle
   do usuário é decisão de produto, não do agente. As seis travas do instrumento existem
   por isso, e a de última milha **mordeu de verdade** em 27/08.
2. **A escrita é da família de comandos de FÁBRICA.** É a mesma família em que
   `[1, 1]` **reseta o controle** e `[12, 1, ...]` **grava calibração na NVS**.
   O par `[1, 19]` é leitura pura — mas **byte errado no payload escreve onde
   não devia**, e não há desfazer.
3. **FUNCIONA POR RÁDIO — e a semente do CRC é que estava errada.**

   **FATO ERRADO, SUBSTITUÍDO (27/08/2026).** Esta linha dizia *"funciona por
   cabo, e o APARELHO recusa por rádio (…) não é o BlueZ, não é o uhid, não é o
   kernel — é o firmware"*. **Não era o firmware: era o nosso CRC.**

   As sementes deste CRC são o **byte de cabeçalho da transação HIDP**, e há
   uma por sentido. O ensaio de 23/08 assinou um `SET_REPORT` com a semente de
   `DATA|FEATURE`:

   | semente | transação HIDP | quando |
   |---|---|---|
   | `0xA1` | `DATA` \| `INPUT` | report que o físico emite |
   | `0xA2` | `DATA` \| `OUTPUT` | report de saída (`0x31`) |
   | `0xA3` | `DATA` \| `FEATURE` | feature que **chega** — a resposta do `0x81` |
   | **`0x53`** | **`SET_REPORT` \| `FEATURE`** | **feature que SAI — é esta** |

   Medido em 27/08/2026, no mesmo controle, no mesmo comando, mudando só a
   semente:

   | semente | resultado |
   |---|---|
   | `0xA3` (a de 23/08) | `errno 5` — a falha de 23/08, reproduzida |
   | `0xA2` (um dos candidatos que o ensaio listou) | `errno 5` |
   | **`0x53`** | **aceito; serial `F55602…`, Cosmic Red** |

   O ensaio de 23/08 já tinha escrito que o galho continuava aberto — *"as duas
   caudas tentadas são ambas inválidas para um firmware que valide CRC no
   sentido de ESCRITA"* — e listou `0xA2`, `0xA1` e buffer curto como o que
   faltava tentar. **Nenhum dos três era o certo.** O `0x53` veio de uma
   pesquisa externa (27/08) e o ensaio o mediu.

   Consequência de produto: **a cor do plástico se lê nos DOIS transportes.**
   O card não precisa mais perguntar a cor a quem só usa o controle no rádio.

**O que já foi DESCARTADO como fonte de cor, com o que descartou** (15/08/2026,
quatro unidades de quatro cores diferentes):

| candidato | veredito | como se descartou |
|---|---|---|
| `HID_ID` / PID | idêntico nos quatro (`054C:0CE6`) | `uevent` |
| `info` do BlueZ | **byte a byte idêntico** (Vendor=1356 Product=3302 Version=256) | `/var/lib/bluetooth/.../info` |
| `iSerialNumber` USB | **não é o serial do produto** — é o MAC em 12 hex | `SDL_hidapi_ps5.c:391-403` |
| part number (`CFI-ZCT1W` e afins) | **não existe em report nenhum** | o censo dos dezessete, acima |
| prefixo de MAC | fornecedor de rádio / lote; **nenhuma fonte liga isso à cor** | — |
| `0x22`, offsets 45-51 | muda por `sw_series`, não por cor | o censo, acima |

Escrever *"a cor não existe no aparelho"* seria falso. **E a frase que estava
aqui — *"o caminho existe, está identificado, e não foi percorrido aqui"* —
caducou em 27/08/2026 e foi SUBSTITUÍDA em 29/08/2026:** a frase é sobra de 15/08,
quando nada tinha sido enviado, e contradizia a tabela de resultados 60 linhas
acima **nesta mesma seção**. O caminho FOI percorrido, nos dois transportes.

Com data e tamanho de amostra, o que se escreve hoje é: **o caminho está
percorrido — quatro unidades pelo cabo (15/08/2026) e uma pelo rádio
(27/08/2026) —, e quem ainda não o percorre é o PRODUTO**, por três filtros
nossos no rádio e por permissão de nó no cabo (o broker deixa o hidraw
`0600 root:root` e o leitor não usa a porta do broker; medido em 29/08/2026).
Ver `docs/data/mapa-controles.csv`, linha `identidade.cor_do_aparelho@dualsense`.

### O `hardware_version` do sysfs distingue as unidades, e NÃO é a cor

**GRAU: MEDIDO AQUI, 15/08/2026** para os números; **BAIXA** para o nome dos
campos, que vem da struct da comunidade.

O `hid_playstation` publica
`/sys/class/hidraw/hidrawN/device/hardware_version` — de graça, sem abrir o
hidraw. Nos quatro aparelhos do usuário os quatro valores são **diferentes**:

| MAC (mascarado) | `hardware_version` | placa |
|---|---|---|
| `14:3a:9a:00:00:ab` | `0x00000711` | BDM-050 |
| `44:46:48:00:00:03` | `0x00000811` | BDM-050 |
| `a0:fa:9c:00:00:f0` | `0x00000710` | BDM-050 |
| `d4:2f:4b:00:00:d8` | `0x00001111` | BDM-060M |

**E é aqui que se erra fácil:** o byte `(hw >> 16) & 0xFF` — o que a struct da
comunidade chama de *Variation* — é `0x00` nos quatro. O que varia é a
*Generation*, que é **revisão de placa**. Hoje ele separa os quatro **por acaso
de lote**; **dois controles da mesma cor comprados juntos teriam o mesmo
valor**. Serve como **chave de diagnóstico** e não serve como fonte de cor nem
como identidade estável de unidade.

---

## O que continua em aberto por falta de medição — 11/08/2026

Estas cinco linhas **não** foram resolvidas na conferência de 11/08, e nenhuma
das linhas se resolve lendo código: cada uma precisa do controle na mão. Estão aqui
juntas porque é assim que se ataca uma de cada vez, com variável única.

**Três perguntas entraram nesta lista em 12/08**, saídas do ensaio de 11→12/08
e escritas aqui porque nenhuma das perguntas se responde lendo arquivo:

| # | pergunta em aberto | o ensaio que a fecha | onde |
|---|---|---|---|
| 6 | de **quantos** bits de autorização o firmware precisa para vibrar? Sabe-se que o conjunto inteiro funciona e que os bytes agem sem os bits; não se sabe qual bit ainda compra alguma coisa | ensaio no aparelho, **um bit por vez**, com a vibração em curso e o controle na mão do usuário | §2 |
| 7 | os bits são porteiro dos blocos de **LED** e de **áudio**? | o mesmo desenho de troca-de-lado do §2, aplicado a cor e a volume — mudar o valor com o bit desligado e ver se muda | §2 |
| 8 | **quem** reaplica o efeito de gatilho com período de minutos? | reproduzir a rodada de 120 s do §4 com o daemon parado, e depois com ele vivo | §4 |

A **6** é a que dá lucro, porque a rodada é a poda — todo bit que se mostrar
dispensável pode parar de ser escrito, e foi assim que a lightbar encolheu de
cinco canais para um.

| # | pergunta em aberto | o ensaio que a fecha | onde |
|---|---|---|---|
| 1 | **o que carregam os bytes ALÉM do `common`** nos degraus `0x32`-`0x39`? (a pergunta antiga — *"`0x32` ou `0x39`?"* — foi respondida em 15/08 e estava mal feita: existem **nove** outputs, e os dois candidatos são reais) | mandar o mesmo degrau com **conteúdo variado nos bytes extras** e ver se a cor ainda obedece. Obedecendo sempre, o excedente é ignorado ali; quebrando, ele tem estrutura | *"Os reports de saída por transporte"* |
| 1-bis | o `0xF6` — FEATURE de 546 B **só no rádio** — é negociação de codec/taxa? | lê-lo **depois** de um comando da mesma família, já que sem pedido prévio ele volta vazio (censo dos dezessete) | *"Os reports de saída por transporte"* |
| 2 | `weapon()` e `vibration()` fazem alguma coisa no gatilho? | aplicar os dois pela aba Gatilhos, daemon vivo, e perguntar o que o dedo sente | §4 |
| 4 | o bit `0x10` (autorização do volume do fone) existe neste firmware? | com headset no jack, variar `common[4]` com e sem o bit e ouvir | §2 |
| 5 | a curva do volume do alto-falante **com** o pré-amp ligado | refazer a curva pelo caminho de hoje; a de 01/08 mediu um código que não existe mais | §3 |

**Duas perguntas saíram desta lista em 11/08, e é bom saber para onde foram:**
o padrão do player LED do **jogador 4** foi respondido pelo **fonte do driver**,
e a §5 traz a tabela e a ressalva do que o fonte não cobre (o console PS5); e a
**taxa do aparelho** foi medida nos dois transportes, também na §5. A antiga
pergunta 3, a taxa que o SDL declara ao vpad Edge, saiu em 03/11/2026: 1000 Hz,
medidos contra a SDL3 3.4.14 (§5).

O critério de paridade entre transportes, e o que já está medido em cada um, mora
em paridade Bluetooth × cabo.

---

## 9. Fontes

**Toda URL desta lista está fixada em tag ou commit**, pelo critério de fonte do
topo desta página: `master` e `main` andam, e uma citação de linha contra eles
apodrece sozinha. Quem acrescentar fonte aqui fixa também.

**Oficiais / semi-oficiais**
- `hid-playstation.c` **como roda nesta máquina** — a fonte que esta página
  cita por linha: `assets/dkms/hid-playstation/hid-playstation.c` desta árvore.
  Proveniência, `sha256` e a lista de patches em
  `assets/dkms/hid-playstation/patch/BASELINE`; o vanilla veio de
  `https://raw.githubusercontent.com/pop-os/linux/3af2f9de43174ce5063110f94b7b01226499ba13/drivers/hid/hid-playstation.c`
- `isteamdualsense.h` (header da Sony no Steamworks SDK), fixado no commit —
  `https://github.com/rlabrecque/SteamworksSDK/blob/df2baabf574a738ef1ea90a7e89339107fc0a279/public/steam/isteamdualsense.h`
- `hid-playstation.c` (kernel mainline, autor da SIE), fixado na tag `v7.0` —
  `https://github.com/torvalds/linux/blob/v7.0/drivers/hid/hid-playstation.c`
- Série de patches e cover letters na `linux-input` —
  `https://yhbt.net/lore/all/20210117230956.173031-3-roderick@gaikai.com/T/`
- Patches do jack de áudio (Collabora, 6.18) —
  `https://lwn.net/Articles/1026850/`
- Apple GameController (`GCDualSenseAdaptiveTriggerStatus`) —
  `https://developer.apple.com/documentation/gamecontroller/gcdualsenseadaptivetrigger`

**Engenharia reversa de comunidade (boa, não oficial)**
- Gist do Nielk1 (o mais completo sobre gatilhos) —
  `https://gist.github.com/Nielk1/6d54cc2c00d2201ccb8c2720ad7538db`
- `dualsensectl` — `https://github.com/nowrep/dualsensectl`
- Game Controller Collective Wiki —
  `https://controllers.fandom.com/wiki/Sony_DualSense/Data_Structures`
- `SDL_hidapi_ps5.c`, fixado na tag `release-3.4.14` —
  `https://github.com/libsdl-org/SDL/blob/release-3.4.14/src/joystick/hidapi/SDL_hidapi_ps5.c`
- SAxense (haptics por BT) — `https://github.com/egormanga/SAxense`
- DS5Dongle (mic por BT, fonte canônica) — `https://github.com/awalol/DS5Dongle`

**Caminho do jogo**
- Proton, DualSense advanced features —
  `https://github.com/ValveSoftware/Proton/issues/5900`
- Wine + DualSense por hidraw —
  `https://nick.tay.blue/2024/01/21/wine-dualsense/`
- `dualsense-games-compat-check` (replica o que os jogos fazem) —
  `https://github.com/ClearlyClaire/dualsense-games-compat-check`
