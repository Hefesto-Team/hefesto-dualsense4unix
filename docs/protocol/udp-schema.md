# Protocolo UDP — protocolo UDP dos mods canônico + dialeto do Hefesto

## Endpoint

`127.0.0.1:6969` (UDP). **Fixo** — não há arquivo de configuração que mude isso.

O daemon não lê `daemon.toml` (o próprio código diz
isso no cabeçalho que a GUI escreve no arquivo, `app/actions/emulation_actions.py`).
Host e porta vivem em `DaemonConfig.udp_host` / `DaemonConfig.udp_port`
(`daemon/lifecycle.py`), com o mesmo default do `daemon/udp_server.py`.

Trocar a porta exige `daemon.reload` via IPC **e** um restart do daemon:
`config_overrides` aceita `udp_port` e o campo muda na hora, mas o socket é
aberto uma única vez na sequência de start (`_start_udp`) e o `reload_config`
não reinicia subsistemas — sem o restart, o daemon segue escutando na 6969.

### Quem pode mandar

Qualquer processo local. **Não há autenticação, token ou allowlist**: quem
alcança a porta manda gatilho, cor, player-LED e deadzone no controle do usuário. É
compatibilidade com o protocolo UDP dos mods **por decisão** (ADR-003) — os mods de Cyberpunk,
Forza e Assetto Corsa escrevem cru nessa porta e não têm onde carregar
credencial.

O que contém o estrago é o **bind em loopback**: `DEFAULT_HOST = "127.0.0.1"`,
então a porta não é alcançável de fora da máquina. O rate limit (adiante) é
proteção contra enxurrada, não contra intruso — ele limita o volume de quem já
está autorizado por estar na máquina. Consequência prática a ter em mente: numa
máquina compartilhada, ou com um jogo/mod não confiável rodando, esse processo
tem autoridade total sobre o controle. Não mude `udp_host` para `0.0.0.0`.

## Dois envelopes, a mesma porta

O daemon aceita **os dois** e decide por conteúdo, nunca por adivinhação.

**protocolo UDP dos mods canônico** — é o que o SDK da um terceiro emite. A classe `Packet` do SDK
carrega só `Instruction[] instructions`, e `type` é o ordinal do enum
`InstructionType` serializado por `Newtonsoft.Json`:

```json
{ "instructions": [ {"type": 1, "parameters": [0, 2, 15, 0, 9, 6, 7, 10]} ] }
```

**Dialeto do Hefesto** — textual, é o que a GUI, o CLI e os exemplos usam:

```json
{ "version": 1, "instructions": [ {"type": "TriggerUpdate", "parameters": ["right", "Galloping", 0, 9, 6, 7, 10]} ] }
```

Regra: `version` **ausente** = envelope do protocolo UDP dos mods (contador `udp.envelope_numerado`).
`version` **presente e diferente de `1`** continua sendo descarte com `log.warn`
(V2 5.10). `type` inteiro resolve pela tabela de ordinais; `type` string
continua valendo.

## Ordinais do `InstructionType`

| ordinal | instrução             | aceito |
|---------|-----------------------|--------|
| 1       | `TriggerUpdate`       | sim    |
| 2       | `RGBUpdate`           | sim    |
| 3       | `PlayerLED`           | sim    |
| 4       | `TriggerThreshold`    | sim    |
| 5       | `MicLED`              | sim    |
| 7       | `ResetToUserSettings` | sim    |
| 0, 6, 8+| `Invalid` / `GetStatus` / `PlayerLEDNewRevision` | não — `udp.unknown_instruction` + `log.warn` |

**O enum do protocolo UDP dos mods não é único no ecossistema.** Quatro fontes públicas foram
conferidas antes de fixar esta tabela:

| fonte                                        | `TriggerThreshold` |
|----------------------------------------------|--------------------|
| `um repositório público de terceiro` — `UDP/InstructionType.cs`  | 4 |
| `um repositório público de terceiro` — `include/udp.hpp` | 4 |
| `um repositório público de terceiro` — `Program.cs`      | 4 |
| `um repositório público de terceiro` — `Program.cs`           | **6** |

O mod de terceiro troca `TriggerThreshold` com `PlayerLEDNewRevision`. Vale a maioria
de 3 contra 1, e o desempate real é que o aplicativo de terceiro é um **servidor**: ele
tem de casar com o que os mods realmente emitem. O ordinal 6 fica **sem
mapeamento de propósito** — um mod do dialeto mod de terceiro falha de forma visível
em vez de mexer no que não foi pedido.

## Instruções

Coluna **efeito real** = o que o daemon faz de fato. Nenhuma linha é
aspiracional: é o que `daemon/udp_server.py` executa, com teste para cada uma.

| type                  | layout UDP                     | layout Hefesto      | efeito real |
|-----------------------|--------------------------------|---------------------|-------------|
| `TriggerUpdate`       | `[idx, side, mode, p1..pN]`    | `[side, preset, …]` | O preset de `core/trigger_effects.py` vira o bloco do gatilho e vai à **camada do jogo** do controle de destino (`set_game_trigger_for`), como o que o jogo manda pelo pad virtual: o perfil de cada controle fica intacto embaixo e o gesto da pessoa vence até o mod repintar. Modos: ver abaixo. |
| `RGBUpdate`           | `[idx, r, g, b]`               | idem                | A barra do jogador `idx + 1` (`apply_output_for`), com clamp em 0-255. |
| `PlayerLED`           | `[idx, b1..b5]` (5 booleanos)  | `[idx, bitmask]`    | Os LEDs de jogador do controle `idx + 1` (`apply_output_for`). Desambiguado por aridade (6 params = protocolo UDP dos mods). |
| `MicLED`              | `[idx, MicLEDMode]`            | `[state]`           | O LED do mic do controle `idx + 1` (no dialeto `[state]`, o destino do seletor). `Pulse` (1) **degrada** para aceso, com `udp.mic_led.pulse_degradado`. |
| `TriggerThreshold`    | `[idx, side, value]`           | `[side, value]`     | **Deadzone do gatilho no gamepad virtual** — ver abaixo. |
| `ResetToUserSettings` | `[idx]` ou `[]`                | `[]`                | **PARCIAL:** solta o gatilho que o protocolo UDP dos mods pintou (o do perfil volta) e zera as deadzones, só do controle `idx + 1`, ou de todos sem índice. Não restaura cor/player-LED/mic. |

`side` aceita `"left"`/`"right"` ou o ordinal do enum `Trigger` (1=Left, 2=Right).

Instrução desconhecida incrementa `udp.unknown_instruction` e emite `log.warn`
— nunca é aceita em silêncio. Erro dentro de uma instrução conhecida
incrementa `udp.error.<type>`; sucesso incrementa `udp.applied.<type>`.

Não há validação por pydantic neste caminho: o parse é `json.loads` + checagem
de tipo por instrução, no próprio `UdpHandler`.

## Modos de gatilho do protocolo UDP dos mods (`TriggerMode`)

**Traduzidos** — o preset do Hefesto tem a mesma assinatura de parâmetros que o
helper C# correspondente (conferido em `UDP/Instruction.cs`):

| ordinal | `TriggerMode` do protocolo UDP dos mods      | preset do Hefesto        |
|---------|---------------------------|--------------------------|
| 0       | `Normal`                  | `Off` |
| 12      | `CustomTriggerValue`      | `Custom` (o 1º param é o `CustomTriggerValueMode`, traduzido para o modo HID) |
| 13      | `Resistance`              | `Resistance` |
| 14      | `Bow`                     | `Bow` |
| 15      | `Galloping`               | `Galloping` |
| 16      | `SemiAutomaticGun`        | `SemiAutoGun` |
| 17      | `AutomaticGun`            | `AutoGun` |
| 18      | `Machine`                 | `Machine` |
| 20-26   | `OFF`, `FEEDBACK`, `WEAPON`, `VIBRATION`, `SLOPE_FEEDBACK`, `MULTIPLE_POSITION_FEEDBACK`, `MULTIPLE_POSITION_VIBRATION` | os presets de mesmo nome |

Isso é mapeamento **semântico**, não transcrição de bytes: cada modo passa a
usar a implementação que o Hefesto já tem para aquele nome — a mesma que a GUI
e os perfis usam. Os bytes HID resultantes podem diferir dos do protocolo UDP dos mods.

**Aproximados** — os doze modos prontos do SDK (`GameCube` a `VibrateTriggerPulse`,
mais `VibrateTrigger10Hz`) são curvas de força fechadas: o mod não manda
parâmetro nenhum, e o efeito inteiro mora numa tabela de bytes interna do protocolo UDP dos mods.
Essa tabela não está publicada sob licença que permita copiá-la, então o Hefesto
não a transcreve: cada modo vira o preset mais próximo, numa tabela própria, e
qualquer parâmetro que o mod mande junto sai.

| ordinal | `TriggerMode` do protocolo UDP dos mods  | preset do Hefesto | parâmetros |
|---------|-----------------------|-------------------|------------|
| 1       | `GameCube`            | `Weapon`          | `[7, 8, 200]` (o estalo perto do fim do curso) |
| 2       | `VerySoft`            | `Resistance`      | `[0, 1]` |
| 3       | `Soft`                | `Resistance`      | `[0, 2]` |
| 10      | `Medium`              | `Resistance`      | `[0, 4]` |
| 4       | `Hard`                | `Resistance`      | `[0, 5]` |
| 5       | `VeryHard`            | `Resistance`      | `[0, 7]` |
| 6       | `Hardest`             | `Resistance`      | `[0, 8]` |
| 7       | `Rigid`               | `Rigid`           | `[0, 255]` |
| 8       | `VibrateTrigger`      | `Vibration`       | `[0, 4, 40]` |
| 9       | `Choppy`              | `Vibration`       | `[0, 3, 15]` (vibração lenta e fraca) |
| 11      | `VibrateTriggerPulse` | `Vibration`       | `[0, 5, 6]` |
| 19      | `VibrateTrigger10Hz`  | `Vibration`       | `[0, 4, 10]` |

A resistência começa no início do curso e a força cresce de `VerySoft` a
`Hardest`. É uma aproximação: a sensação no gatilho não é a do protocolo UDP dos mods, e os bytes
também não. Cada pedido aproximado que chega a pintar o gatilho incrementa
`udp.trigger.aproximado`, um contador de chave fixa. Vale na camada do jogo, pelo
índice do jogador, no cabo e no rádio.

## `controllerIndex`

**É o jogador:** índice `0` é o jogador 1, `1` o jogador 2, até o `3`, o jogador
4, pelo mesmo número do cartão «Controle N» (`CoopManager.numeros_de_jogador`).
No layout canônico do protocolo UDP dos mods, cada instrução com índice escreve **só no controle
dele**, cabo ou rádio, mesmo com o seletor da aba Conexões em «Todos». Com um
controle só e sem MAC resolvido (o DualSense por cabo sem serial, que fica fora
da fila do co-op), o índice `0` é ele, pela rota sem endereço.

Índice **sem controle na mesa** (o `7`, ou o `3` com dois controles) é
descartado e contado em `udp.indice_sem_jogador`, com um `log.warn` por tipo e
índice (o índice fora de 0-3 avisa uma vez por tipo). Nunca vira «todos»: a instrução não conta em `udp.applied.*` nem em
`udp.error.*`.

O dialeto do Hefesto, sem índice (`TriggerUpdate [side, mode, …]`,
`MicLED [state]`, `TriggerThreshold [side, value]`), segue o destino do
seletor.

## `TriggerThreshold` — o que a chave faz (e onde não faz nada)

No protocolo UDP dos mods, `TriggerThreshold` **não é um efeito háptico**. É um corte no valor
ANALÓGICO que o gatilho entrega ao gamepad emulado:

```
valor_entregue = valor_bruto >= limiar ? valor_bruto : 0
```

Corte seco, sem reescala. O DualSense não tem campo de limiar no report de
saída — não existe forma de o hardware honrar isso —, então o Hefesto aplica
no mesmo ponto que o protocolo UDP dos mods: a fronteira entre o controle físico e o pad virtual
(`daemon/subsystems/gamepad.py`, `cortar_pelo_limiar`, chamado pelo
`dispatch_gamepad` do P1 e pelo `forward_all` do co-op).

Consequências que o autor do mod precisa saber:

- **Só vale com a emulação de gamepad ligada.** Em Modo Nativo (jogo lendo o
  controle físico direto) não existe pad virtual onde cortar: o limiar fica
  guardado e não faz nada. O daemon loga `udp_trigger_threshold` em `info`
  toda vez que o valor muda — é por aí que se audita.
- **Vale para cada jogador, por MAC.** Com o `controllerIndex` do protocolo UDP dos mods, o
  limiar é do jogador pedido; sem índice, do destino da aba Conexões, ou de
  cada controle aberto em «Todos». O pad virtual de cada jogador (o do P1 e os
  do co-op) corta o seu.
- **É pegajoso.** Um limiar alto sobrevive à saída do mod. `ResetToUserSettings`
  (ou reiniciar o daemon) volta ao padrão `0`.
- Estado corrente exposto em `StateStore.udp_trigger_threshold_de(mac)` e
  `udp_trigger_thresholds_por_controle`; contador
  `udp.trigger_threshold.<side>`.

## Fidelidade ao protocolo UDP dos mods original — o que falta

O envelope e as seis instruções acima já são aceitas no formato canônico do
protocolo UDP dos mods. O que **ainda não** funciona sem adaptação, para não haver ilusão:

| lacuna | consequência para o mod |
|--------|--------------------------|
| Modos de gatilho "prontos" (12 dos 19 helpers de `Instruction.cs`: `Normal` à parte, todos de `GameCube` a `VibrateTriggerPulse`) | aproximados pelo preset mais próximo (tabela acima); a sensação no gatilho não é a do protocolo UDP dos mods |
| `PlayerLEDNewRevision` (ordinal 6) | `udp.unknown_instruction`; sem efeito |
| Mods do dialeto mod de terceiro (ordinal 6 = `TriggerThreshold`) | `udp.unknown_instruction`; sem efeito |
| `controllerIndex` sem controle na mesa | descartado, com `udp.indice_sem_jogador` |
| `MicLED` modo `Pulse` | acende fixo em vez de pulsar |
| `GetStatus` / qualquer resposta no fio | não há canal de resposta; um mod que espere confirmação do protocolo UDP dos mods não a recebe |
| `ResetToUserSettings` | devolve só o gatilho do perfil e a deadzone |

Os modos "prontos" são a maioria dos atalhos do SDK, e é por eles que um mod
simples começa: por isso se aproximam em vez de falhar, e a lacuna que fica é a
fidelidade da sensação, não o pedido ignorado.

## Teto

O valor que chega de fora nunca vira nome de contador nem chave do diário:

- `PlayerLED` aceita a máscara de 0 a 31; fora disso, `udp.error.PlayerLED`.
  O contador é `udp.player_led`.
- O limiar de `TriggerThreshold` se apara em 0-255, como a cor do `RGBUpdate`.
- Um datagrama aplica no máximo 32 instruções; as demais saem, contadas em
  `udp.instrucoes_demais`.
- As linhas da porta (`udp_parse_error`, `udp_unknown_instruction`,
  `udp_instruction_error`, `udp_trigger_threshold`, `udp_reset_to_user_settings_parcial`
  e os vizinhos) se juntam no diário: a primeira ocorrência sai na hora, e a
  rajada, numa linha com `vezes=`.
- O `StateStore` guarda no máximo 1024 contadores; um nome novo além disso
  conta em `contadores.acima_do_teto`.

## Rate limiting

Dois limites sobrepostos (V3-1):

- Global: 2000 pkt/s agregados.
- Per-IP: 1000 pkt/s.

IPs inativos evictados por `_sweep` periódico (máximo 1x/s).

## Extensões futuras (v2)

Schema nomeado (`{"type": "trigger", "side": "left", "mode": "Rigid", "params": {"position": 5, "force": 200}}`) previsto para v1.x+, sem pressa. Até lá, clientes enviam v1.
