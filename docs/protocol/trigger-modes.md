# Os modos de gatilho: o nome no código e o valor no fio

O que cada byte de modo faz no firmware, com o grau e as medições, está no
[§4 da referência canônica do DualSense](dualsense-referencia-canonica.md#4-gatilhos-adaptativos). Esta página só
traduz os nomes do código.

## A enum `TriggerMode` (`core/trigger_effects.py`)

| nome | valor | o firmware entende |
|---|---|---|
| `OFF` | `0x00` | desliga |
| `DESLIGADO_OFICIAL`, alias `RIGID_B` | `0x05` | Off, oficial |
| `FEEDBACK`, alias `RIGID_A` | `0x21` | Feedback, oficial |
| `WEAPON`, alias `RIGID_AB` | `0x25` | Weapon, oficial |
| `VIBRATION`, alias `PULSE_AB` | `0x26` | Vibration, oficial |
| `BOW`, alias `PULSE_A` | `0x22` | Bow, não oficial |
| `GALLOPING` | `0x23` | Galloping, não oficial |
| `MACHINE` | `0x27` | Machine, não oficial |
| `RIGID` | `0x01` | Simple_Feedback, legado |
| `PULSE` | `0x02` | Simple_Weapon, legado |
| `SIMPLE_VIBRATION`, alias `PULSE_B` | `0x06` | Simple_Vibration, legado |

Os aliases ficam porque perfis gravados no disco os usam. Os modos de depuração (`0xFC`-`0xFE`,
`MODOS_DE_DEPURACAO`) corrompem o estado do gatilho e o `custom()` os recusa.

## Os efeitos e o modo que cada um manda

| efeito | parâmetros | manda |
|---|---|---|
| `off()` | — | `0x00` |
| `rigid(position, force)`, `simple_rigid(strength)`, `resistance(start, force)`, `feedback(position, strength)` | posição 0–9, força | `0x21` com a máscara de zonas |
| `slope_feedback(start, end, start_strength, end_strength)` | início, fim, forças 1–8 | `0x21`, a força interpolada e as zonas depois do fim com a força final |
| `multi_position_feedback(strengths)` | 10 forças | `0x21`, uma força por zona |
| `multi_position_vibration(frequency, strengths)` | frequência e 10 amplitudes | `0x26` |
| `weapon(start, end, force)`, `pulse_b(start, end, force)` | início 2–7, fim até 8, força | `0x25` (`25 24 00 05` com os padrões 2, 5 e 200) |
| `vibration(position, amplitude, frequency)`, `machine(start, end, strength, frequency)` | zonas, força 1–8, frequência 1–255 | `0x26`, frequência no byte 9 |
| `pulse_a(start, end, force)` | início, fim até 8, força | `0x22`, o arco (`22 84 00 2D` nos padrões) |
| `bow(...)`, `galloping(...)`, `semi_auto_gun(...)`, `auto_gun(...)` | os de 01/08/2026 | `0x26` com os bytes de 01/08, travados em `tests/unit/test_gatilho_e_luz.py` |
| `pulse()` | — | `0x02` |
| `custom(mode, forces)` | modo e 7 forças | o modo pedido, fora os de depuração |

Nos perfis, os nomes vêm do dicionário de efeitos do mesmo arquivo (`Rigid`, `PulseA`, `Weapon`, `MultiPositionVibration`
e os outros); o que cada um aceita está em [os perfis](../usage/perfis.md).
