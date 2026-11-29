# Escrever um perfil à mão

A aba Perfis cria e edita perfis sem digitar nada. Esta página é para quem quer
escrever ou revisar o arquivo.

Os perfis ficam em `~/.config/hefesto-dualsense4unix/profiles/<nome>.json`.
Cada gravação guarda a versão anterior, e o `profile restore <nome>` da linha
de comando a traz de volta ([cli.md](cli.md)).

## Um exemplo

```json
{
  "name": "corrida",
  "version": 1,
  "match": {"type": "criteria", "window_class": ["steam_app_1091500"]},
  "priority": 10,
  "triggers": {
    "left":  {"mode": "Resistance", "params": [3, 5]},
    "right": {"mode": "Galloping", "params": [0, 9, 7, 7, 10]}
  },
  "leds": {"lightbar": [255, 80, 0]},
  "rumble": {"passthrough": true}
}
```

Só `name` e `match` são obrigatórios. **Campo ausente é campo sem opinião**: o
perfil não mexe naquilo quando entra.

| Campo | O que é |
|---|---|
| `name`, `version`, `match`, `priority` | o nome e quando o perfil entra ([Quando o perfil entra](#quando-o-perfil-entra)) |
| `triggers` | os gatilhos ([Os modos de gatilho](#os-modos-de-gatilho)) |
| `leds` | a barra de luz (`lightbar`, `lightbar_brightness` de 0.0 a 1.0) e a cor automática por número (`auto_player_colors`, ligada por padrão) |
| `rumble` | a vibração: `passthrough`, e a força em `policy` (`economia`, `balanceado`, `max`, `auto`, `custom`) com `custom_mult` |
| `meus_toques` | o controle vibra a cada botão que você aperta, além do jogo ([Os meus toques](#os-meus-toques)) |
| `button_actions`, `key_bindings` | o que cada botão faz fora do jogo ([hotkeys.md](hotkeys.md)) |
| `remapeamento` | trocar um botão por outro no jogo, nos quatro controles (`{"cross": "circle"}`) |
| `movimento` | a mira pelo giroscópio |
| `mouse`, `teclado_emulado`, `suppress_desktop_emulation` | o mouse e o teclado do controle |
| `ativacao`, `analogicos`, `cursor` | a acessibilidade: como o botão ativa, a zona morta e a curva dos analógicos, e o cursor ([A acessibilidade do controle](#a-acessibilidade-do-controle)) |
| `mic`, `speaker` | o microfone e o alto-falante |
| `mode` | o modo que o perfil pede ([modos.md](modos.md)) |
| `estilo` | o Estilo de jogo (`fps`, `corrida`, `acao`, `terror`, `retro` e outros). Num perfil com estilo, a lista de efeito que ninguém escolheu vale «Do estilo»; sem estilo, vale «—» |
| `controllers` | ajustes de um controle só ([Por controle](#por-controle)) |
| `ponte` | o que o Hefesto aprendeu sobre o jogo ([O que o Hefesto aprende](#o-que-o-hefesto-aprende)) |

## Quando o perfil entra

O `match` tem três formas:

- `{"type": "criteria", ...}`: entra quando a janela em foco casa;
- `{"type": "any"}`: vale sempre, fora de jogo, quando nenhum outro casa;
- `{"type": "manual"}`: nunca entra sozinho, só quando você o escolhe.

Na forma `criteria`:

- os campos preenchidos (`window_class`, `window_title_regex`, `process_name`)
  precisam casar **todos**;
- dentro de uma lista, basta um: `"window_class": ["a", "b"]` casa com qualquer
  dos dois;
- `window_title_regex` procura em qualquer parte do título;
- `process_name` casa com o nome do executável (`/proc/<pid>/exe`).

Em empate, ganha a maior `priority`. Um perfil com regra de janela ganha sempre
de um perfil `any`, qualquer que seja a prioridade, e um perfil `any` não entra
num jogo.

**Jogo da Steam: use só a `window_class`.** A janela de um jogo da Steam é
`steam_app_<número do jogo>`. Não ponha `process_name` junto: pelo Proton, o
executável é o do Wine, nunca o `.exe` do jogo, e o perfil deixa de casar. Se
um perfil de jogo não entra, este é o primeiro suspeito
([troubleshooting.md](troubleshooting.md)).

Para descobrir os valores de uma janela, com a janela em foco:

```bash
xprop WM_CLASS                          # clique na janela; o segundo valor é o que vale
xdotool getactivewindow getwindowname   # o título
xdotool getactivewindow getwindowpid    # o processo; depois, readlink /proc/<pid>/exe
```

No editor da aba Perfis, escolher o jogo em **Nome do jogo** monta a regra por
você.

## Os modos de gatilho

O `mode` de cada gatilho tem de ser um destes 19 nomes, ou o perfil não
carrega: `Off`, `Rigid`, `SimpleRigid`, `Pulse`, `PulseA`, `PulseB`,
`Resistance`, `Bow`, `Galloping`, `SemiAutoGun`, `AutoGun`, `Machine`,
`Feedback`, `Weapon`, `Vibration`, `SlopeFeedback`, `MultiPositionFeedback`,
`MultiPositionVibration`, `Custom`.

| Modo | Parâmetros | Exemplo |
|---|---|---|
| `Off` | nenhum | `[]` |
| `Rigid` | posição, força | `[5, 200]` |
| `Resistance` | início, força (0 a 8) | `[3, 5]` |
| `Bow` | início, fim, força, estalo | `[1, 7, 8, 8]` |
| `Galloping` | início, fim, pé 1, pé 2, frequência | `[0, 9, 7, 7, 10]` |
| `Machine` | início, fim, força (1 a 8), frequência (a Metralhadora; os seis valores antigos ainda abrem, e o que passa da faixa encosta no limite) | `[2, 9, 4, 40]` |
| `Weapon` | início, fim, força | `[2, 5, 200]` |
| `Vibration` | posição, amplitude, frequência | `[3, 4, 40]` |

Valor fora da faixa impede o perfil de carregar. A tabela completa está em
[trigger-modes.md](../protocol/trigger-modes.md). Os nomes do protocolo UDP dos mods (`Medium`,
`Soft`, `Hard`, `GameCube` e parecidos) não são modos do Hefesto.

## O microfone e o alto-falante

```json
{
  "mic": {"button_toggles_system": true, "volume": 70, "muted": false},
  "speaker": {"volume": 180, "muted": false, "rota": 2}
}
```

- Na seção `mic`, o `button_toggles_system` é obrigatório: diz se o botão do
  microfone do controle cala também o microfone do computador. O `volume` do
  microfone vai de 0 a 100 (por cento). O `muted` só vale quando você troca de
  perfil de propósito, para abrir um jogo não desfazer um mudo que você pôs.
- Na seção `speaker`, o `volume` vai de 0 a 255 e é obrigatório. Para o mudo,
  escreva o volume que quer de volta e `"muted": true`. A `rota` vai de 0 a 3:
  `0` e `1` mandam o som ao fone, `2` o divide entre o fone e o alto-falante do
  controle, e `3` manda tudo ao alto-falante. Sem `rota`, o Hefesto não mexe no
  caminho do som.

## O mouse do controle

```json
{"mouse": {"enabled": true, "speed": 8, "scroll_speed": 1}}
```

`speed` vai de 1 a 12 e `scroll_speed` de 1 a 5. Sem a seção, entrar no perfil
não liga nem desliga o mouse. `"suppress_desktop_emulation": true` desliga o
mouse e o teclado do controle enquanto o perfil vale, para jogos que leem o
controle direto; o PS + Options continua valendo por cima dele.

## Por controle

Com mais de um controle, cada um pode ter a própria cor, gatilho, vibração e
som dentro do mesmo perfil:

```json
{"controllers": {"aabbcc000002": {"leds": {"lightbar": [0, 120, 255]}}}}
```

A chave é o endereço do controle, com ou sem os dois-pontos
(`AA:BB:CC:00:00:02` vira `aabbcc000002`). O que não estiver ali vem do perfil,
campo a campo. Aceita `leds`, `triggers`, `rumble`, `speaker`, `mic`,
`sensores`, `movimento`, `ativacao` e `analogicos`. O `rumble` daqui aceita `policy` (sem
`auto`), `custom_mult`, `motor_forte_pct`, `motor_fraco_pct`, `haptica`, `efeito_haptico`,
`efeito_imersao` e `meus_toques`. O modo não é por controle: é um só, o `mode` do perfil, e vale para todos
os controles. Um perfil antigo que traz a chave `mascara` num controle carrega, e a máscara passa a
valer como o modo de todos os controles.

## Os meus toques

O controle vibra a cada entrada de quem joga (botão, gatilho, analógico, chacoalhar e touchpad),
além do que o jogo manda. Sem a seção, o controle vibra só pelo jogo, como sempre.

```json
{"meus_toques": {"modo": "jogo_e_meus_toques", "forca": 60, "touchpad": {"leitura": "pelos_lados"}}}
```

- `modo`: `so_o_jogo` (o padrão), `jogo_e_meus_toques` ou `so_meus_toques`.
- `forca`: o teto do toque, de 0 a 100 %. `mistura`: `maior` (o maior entre o jogo e o toque) ou
  `somar`.
- `botoes`, `gatilhos`, `chacoalhar`: de onde vem o toque (todos ligados de fábrica).
  `analogicos`: `desligado`, `movimento` (o de fábrica) ou `posicao`.
- `touchpad`: `leitura` (`desligado` de fábrica, `pelos_lados` ou `mistura`), `altura` (`forca`,
  `invertida` ou `fixa`), `dedo_parado` (`vibra` ou `so_o_toque`), `deslize_rapido` e `clique`.
- Dentro de um controle, a seção mora no bloco `rumble` do controle, em `meus_toques`, e vale inteira
  para ele; o controle que não escolheu segue a do perfil.

Na aba Vibração, a linha **Meus toques** de cada coluna escolhe o `modo`, e o **Ajustar** abre a
`forca` e as fontes (botões, gatilhos, analógicos e touchpad).

## A acessibilidade do controle

Três seções, para quem tem pouca força, pouco alcance ou uma mão só. As três valem
no perfil inteiro, e `ativacao` e `analogicos` também dentro de um controle
(`controllers`). O que a seção não diz fica como o controle entrega.

```json
{"ativacao": {"alternar": ["l1"], "repique_ms": 120},
 "analogicos": {"zona_morta": 10, "curva": "precisa", "mao": "direita"}}
```

- `ativacao`: um botão tem um modo só. `alternar` (um toque prende, outro solta),
  `repetir` (segurado, repete como uma tecla, a `repete_apos_ms` e a
  `repete_por_segundo` vezes por segundo), `travar` (fica preso até o próximo
  botão) ou um gesto, `longo` e `duplo`, que dispara outro botão
  (`longo_ms`, `duplo_ms`). `repique_ms` ignora o tremor (o botão que sobe e
  desce mais rápido que isso conta uma vez), `aperto_minimo_ms` descarta o toque
  curto demais e `ps_travado_ms` deixa tocar o PS e depois o outro botão, em vez
  de apertar os dois juntos.
- `ativacao.sequencia`, a sequência (ou macro): um botão do controle que toca
  vários botões do jogo, um depois do outro. Cada entrada é um botão e os
  `passos` da sequência (`botao` e `ms` até o seguinte, de 0 a 5000, até 32 passos),
  com o `jeito` (`uma_vez`, `repete` enquanto segura ou `alterna`) e o `ritmo`
  (`gravado`, `rapido` ou `devagar`). A gravação, que ouve os botões e anota
  os tempos, é do mapa do controle.
- `analogicos`: `zona_morta` (0 a 50 %), `zona_externa` (0 a 30 %), `curva`
  (`linear`, `precisa`, `estavel` ou `digital`), `sensibilidade` (50 a 150 %),
  `inverter` (`lx`, `ly`, `rx`, `ry`), `trocar` os dois lados ou a `mao`
  (`esquerda` ou `direita`, que já decide a troca) e o início e o fim do curso
  dos gatilhos (`gatilho_inicio`, `gatilho_fim`, até 40 %).
- `cursor`: a `precisao_botao`, que ao ser apertado reduz o cursor a `precisao`
  % (10 a 100), a `permanencia_ms` (clica sozinho depois de andar e parar, de
  300 a 3000, ou 0 para desligar) e o `clique_travado`, o botão que prende o
  clique esquerdo. Vale para o perfil, nunca para um controle só.

Na aba Navegação, a janela **Acessibilidade** escreve estas seções: os cliques
ficam num rascunho, **Guardar** grava o que mudou (em todo perfil, ou só no
controle do «Para»), **Cancelar** larga o rascunho e **Voltar ao padrão** o
enche com o de fábrica.

## O que o Hefesto aprende

A seção `ponte` é a única que o Hefesto escreve sozinho. Quando você troca o
modo de um jogo com PS + R3 e ele funciona, ou quando o modo fica de pé sem
reclamação, o perfil daquele jogo guarda o que deu certo, para não perguntar de
novo:

```json
{"ponte": {"kind": "gamepad", "gamepad_flavor": "dualsense", "steam_input": false,
           "confirmada_em": "2026-08-19T21:30:00-03:00", "confirmada_por": "gesto"}}
```

Só um perfil com a regra do jogo (`steam_app_<número>`) recebe a seção: sem
perfil próprio, o jogo não aprende. Apagar a seção só faz o Hefesto aprender de
novo.

## Pela linha de comando

```bash
hefesto-dualsense4unix profile create corrida --priority 10 --match-class steam_app_1091500
hefesto-dualsense4unix profile create so-quando-eu-quiser --manual
hefesto-dualsense4unix profile list
hefesto-dualsense4unix profile show corrida
hefesto-dualsense4unix profile activate corrida
hefesto-dualsense4unix profile delete corrida --yes
```

O perfil criado pela linha de comando nasce com os gatilhos no «—», sem
resistência do Hefesto; edite o arquivo para o resto.
