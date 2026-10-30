# Protocolo — Trigger Modes (dois níveis)

> ## ATENÇÃO: ATENÇÃO — esta página tem uma nota de verificação de 01/08/2026
>
> **A fonte canônica desta tabela MUDOU.** A tabela passa a ser
> [`dualsense-referencia-canonica.md`](dualsense-referencia-canonica.md), §4,
> que decodifica os modos contra a **enum oficial da Sony** (redistribuída pela
> Valve no Steamworks SDK) e contra três engenharias reversas independentes.
>
> A nomenclatura abaixo (`Rigid_A/B/AB`, `Pulse_A/B/AB`) vem de uma engenharia
> reversa de 2020 e é **opaca**: a nomenclatura não diz o que o firmware entende. Traduzida:
>
> | nome aqui | valor | o firmware entende |
> |---|---|---|
> | `Rigid_A` | 0x21 | **Feedback** (oficial) |
> | `Rigid_B` | **0x05** | **OFF — não faz nada** |
> | `Rigid_AB` | 0x25 | **Weapon** (oficial) |
> | `Pulse_A` | 0x22 | Bow |
> | `Pulse_B` | 0x06 | Simple_Vibration |
> | `Pulse_AB` | 0x26 | **Vibration** (oficial) |
> | `Calibration` | 0xFC | **Debug — CORROMPE o estado** |
>
> E os modos oficiais **não recebem posições cruas**: recebem bitmask de zonas
> e forças de 3 bits com valor `força − 1`. O `AMPLITUDE_SCALE` desta árvore não
> se aplica a eles.
>
> **Consequência a confirmar:** `rigid()`, `simple_rigid()` e `feedback()`
> mandariam OFF. A medição está registrada na
> canônica do DualSense.
>
> O texto abaixo fica como registro do que se acreditava. Pela regra do projeto,
> **fato errado se substitui e decisão medida se data** — e este é o segundo
> caso: a tabela antiga não é um número errado, é o que se acreditava
> antes de a medição contra a enum da Sony. Apagá-la faria
> alguém remedir o que já foi medido, e é esse o teste que decide entre guardar
> e substituir.

> Fonte histórica (até 01/08/2026): `pydualsense >= 0.7.5` (`.venv/lib/.../pydualsense/enums.py`) para HID e README do protocolo UDP dos mods um terceiro para presets de alto nível. Esta tabela é referência para W2.1.

## Arquitetura em dois níveis

O DualSense aceita via HID apenas **10 modos low-level** + array de **7 forces** (bytes 0–255). Os "19 modos" documentados no protocolo UDP dos mods um terceiro são **presets de alto nível**: combinações específicas de `(mode, forces)` com semântica reconhecível (Galloping, Machine, Bow, etc.). Hefesto - DualSense4Unix implementa os dois níveis:

- `hefesto_dualsense4unix.core.controller.IController.set_trigger(side, mode, forces)` — low-level direto.
- `hefesto_dualsense4unix.core.trigger_effects.TriggerEffect` + factories (`galloping(...)`, `machine(...)`, etc.) — high-level, traduzem para `(mode, forces)`.

---

## Nível 1 — HID low-level (pydualsense canônico)

10 modos; todos aceitam 7 bytes de `forces` (posições 0–6).

| ID     | `TriggerModes` enum | Valor | Descrição                                        |
|--------|---------------------|-------|--------------------------------------------------|
| 0x00   | `Off`               | 0     | Sem resistência                                  |
| 0x01   | `Rigid`             | 1     | Resistência contínua                             |
| 0x02   | `Pulse`             | 2     | Resistência em secção                            |
| 0x21   | `Rigid_A`           | 33    | Rigid + modifier A (bit 0x20)                    |
| 0x05   | `Rigid_B`           | 5     | Rigid + modifier B (bit 0x04)                    |
| 0x25   | `Rigid_AB`          | 37    | Rigid + A + B                                    |
| 0x22   | `Pulse_A`           | 34    | Pulse + modifier A                               |
| 0x06   | `Pulse_B`           | 6     | Pulse + modifier B                               |
| 0x26   | `Pulse_AB`          | 38    | Pulse + A + B (base para presets customizados)   |
| 0xFC   | `Calibration`       | 252   | Uso interno de calibração; não expor ao usuário  |

**Report layout** (confirmado em `pydualsense.py:551-567` e `:615-622`):
- `outReport[11]` ou `[12]`: `triggerR.mode.value`.
- `outReport[12..17, 20]` ou `[13..18, 21]`: `triggerR.forces[0..6]`.
- Análogo para `triggerL` nos offsets posteriores (USB) e 9 bytes adiante (BT).

## Nível 2 — Presets de alto nível (protocolo UDP dos mods um terceiro)

Os 19 efeitos nomeados do protocolo UDP dos mods são construídos por factories que produzem `(mode_low_level, forces_array)`. Factories vivem em `src/hefesto_dualsense4unix/core/trigger_effects.py`. Validação de ranges (via pydantic v2 ou `__post_init__`) protege o usuário de valores nocivos ao controle.

| Preset                         | Arity | Parâmetros nomeados                                                                                  | Mapeamento (exemplo)              |
|--------------------------------|-------|------------------------------------------------------------------------------------------------------|-----------------------------------|
| `off()`                        | 0     | —                                                                                                    | `(Off, [0]*7)`                    |
| `rigid(position, force)`       | 2     | `position (0–9)`, `force (0–255)`                                                                    | `(Rigid_B, [position, force, 0, 0, 0, 0, 0])` |
| `simple_rigid(strength)`       | 1     | `strength (0–8)`                                                                                     | atalho de `rigid(0, strength*32)` |
| `pulse()`                      | 0     | —                                                                                                    | `(Pulse, [0]*7)`                  |
| `pulse_a(start, end, force)`   | 3     | `start (0–8)`, `end (1–9, > start)`, `force (0–255)`                                                  | `(0x22 arco, máscara das duas zonas, (força-1) \| (estalo-1)<<3)`, estalo igual à força; o fim encosta na zona 8, a última do arco (ver nota de 08/10) |
| `pulse_b(start, end, force)`   | 3     | `start (2–7)`, `end (start+1 .. 8)`, `force (0–255)`, igual ao `weapon`                              | `(0x25 arma oficial, máscara das duas zonas, força-1 em 3 bits)` |
| `resistance(start, force)`     | 2     | `start_pos (0–9)`, `force (0–8)`                                                                     | `(Rigid_AB, [start, force*32, 0, 0, 0, 0, 0])` |
| `bow(start, end, force, snap)` | 4     | `start (0–8)`, `end (1–9, > start)`, `force (0–8)`, `snap (0–8)`                                     | `(Pulse_AB, [start, end, force*32, snap*32, 0, 0, 0])` |
| `galloping(start, end, foot_a, foot_b, frequency)` | 5 | `start (0–8)`, `end (1–9)`, `foot_a (0–7)`, `foot_b (0–7)`, `frequency (0–255)` | `(Pulse_AB, [start, end, foot_a, foot_b, frequency, 0, 0])` |
| `semi_auto_gun(start, end, force)` | 3 | `start (2–7)`, `end (start+1 .. 8)`, `force (0–8)`                                                | `(Pulse_AB, [start, end, force*32, 0, 0, 0, 0])` |
| `auto_gun(start, strength, frequency)` | 3 | `start (0–9)`, `strength (0–8)`, `frequency (0–255)`                                          | `(Pulse_AB, [start, strength*32, frequency, 0, 0, 0, 0])` |
| `machine(start, end, strength, frequency)` | 4 | `start (0–8)`, `end (1–9, > start)`, `strength (1–8)`, `frequency (1–255)` | `(Vibration 0x26, zonas start..end, força-1 em 3 bits, frequência no byte 9)` |
| `feedback(position, strength)` | 2     | `position (0–9)`, `strength (0–8)`                                                                   | `(Rigid_B, [position, strength*32, 0, 0, 0, 0, 0])` |
| `weapon(start, end, force)`    | 3     | `start (2–7)`, `end (start+1 .. 8)`, `force (0–255, vira 1–8)`                                       | `(0x25 arma oficial, máscara das duas zonas, força-1 em 3 bits)` |
| `vibration(position, amplitude, frequency)` | 3 | `position (0–9)`, `amplitude (0–8)`, `frequency (0–255)`                                     | `(Pulse_A, [position, amplitude*32, frequency, 0, 0, 0, 0])` |
| `slope_feedback(start, end, start_strength, end_strength)` | 4 | `start`, `end`, `start_strength (1–8)`, `end_strength (1–8)`                     | `(Rigid_AB, [start, end, start_strength*32, end_strength*32, 0, 0, 0])` |
| `multi_position_feedback(strengths: list[int])` | 1 lista de 10 | Array com strength por posição                                                          | `(Rigid_AB, pack10to7bytes(strengths))` |
| `multi_position_vibration(frequency, strengths: list[int])` | 2 | `frequency`, array 10 strengths                                                      | `(Pulse_A, [frequency] + pack10to6bytes(strengths))` |
| `custom(mode, forces)`         | 2     | Escape hatch: `mode: TriggerModes`, `forces: list[int]` (7 elementos)                                | `(mode, forces)` literal          |

**Notas:**
- Multiplicador `*32` nas amplitudes normaliza `0–8` (protocolo UDP dos mods nomeado) para `0–255` (HID byte). Factories aplicam a conversão internamente; API pública usa os nomes protocolo UDP dos mods.
- `multi_position_*` comprime array de 10 valores em bits HID — ver `pack10to7bytes()` em `trigger_effects.py` quando implementado.
- **Metralhadora (08/10/2026):** é a vibração da lista oficial (`0x26`), a que bate enquanto o dedo aperta: zonas de `start` a `end` (as duas pontas incluídas) com a mesma força, e a frequência no byte 9 (`26 FC 03 C0 B6 6D 1B 00 00 28 00` com os padrões 2, 9, 4 e 40). Valor fora da faixa encosta no limite mais perto, sem recusar. Os seis valores de antes (`start, end, amp_a, amp_b, frequency, period`) ainda abrem: `amp_a` vira a força, a `frequency` fica, e `amp_b` e `period` saem. A Arma automática e a Vibração seguem como estavam.
- **Rampa de força (08/10/2026):** `slope_feedback(start, end, …)` interpola de `start` a `end` e enche as zonas depois do fim, até a nona, com a força final (máscara `FE 03` com `end = 8`): o fundo do curso não fica sem força.
- **Vibração por posição (08/10/2026):** a frequência `0` com alguma amplitude maior que zero é recusada (`ValueError`), porque o controle lê o bloco como desligado. O perfil em lista de listas, que não tem onde guardar a frequência, sai com `FREQUENCIA_PADRAO_DA_VIBRACAO_POR_POSICAO` (40, o padrão da tela); o dict sem `frequency` também. Frequência explícita, no dict ou no posicional, é mantida. A barra de frequência da aba Gatilhos começa em 1 para este efeito: a tela não oferece o que a fábrica recusa.

---

## Limites e saturação

- `frequency` aceita byte inteiro (0–255) no HID, mas o firmware do DualSense **satura em torno de 150–160 Hz** em modos `Pulse*`. Valores acima mantêm a saturação sem erro.
- `force` e `amplitude` em bytes puros saturam no máximo do motor; não há risco de dano por valores altos.
- Combinações não previstas de `mode` + `forces` podem gerar comportamento indefinido mas não danificar o controle (o firmware ignora bits inválidos).

## `CustomTriggerValue` no CLI

Acesso raw via `hefesto-dualsense4unix test trigger --raw --mode Pulse_AB --forces 0,9,7,7,10,0,0`. Exposição secundária; usuário comum usa presets nomeados. Documentar no guia de criação de perfis como ferramenta de experimentação.

---

## Status dos 4 pontos da auditoria

| Item | Questão original                       | Resposta fechada em V3                                                                      |
|------|----------------------------------------|---------------------------------------------------------------------------------------------|
| 1    | Arity de `Machine` (6 vs 7)            | **4 params nomeados** desde 08/10/2026 (eram 6); o preset manda a vibração oficial `0x26` |
| 2    | Ordem dos params de `PulseB`           | `start, end, force` (3 nomeados) → `forces = [start, end, force, 0, 0, 0, 0]`                |
| 3    | Limite absoluto de `frequency`         | **0–255 aceitos**; saturação de firmware em ~150–160 Hz em modos `Pulse*`                    |
| 4    | Exposição de `CustomTriggerValue` na CLI | **Exposto via `--raw`** em `hefesto-dualsense4unix test trigger`; presets nomeados continuam o default       |

W2.1 destravado.
- **Disparo e Pulso, curva B (08/10/2026):** `weapon` e `pulse_b` mandam a arma oficial (`0x25`): `25 24 00 05` nos padrões 2, 5 e 200 (zonas 2 e 5 na máscara, força 5 de 8). O `0x06` que mandavam é a vibração simples (frequência, amplitude, posição), e os três parâmetros da tela caíam na vibração simples como 2 batidas por segundo numa posição fora do curso. Início e fim fora do domínio da Sony (início 2 a 7, fim até 8) encostam no limite, sem recusar; força 0 desliga. O Pulso, curva A, manda o arco (`0x22`): `22 84 00 2D`, com a força e o estalo iguais à força da tela. A Semi-automática, o Arco e o Galope mantêm os bytes de 01/08 até a sessão às cegas.
