# As fontes da interface

As duas famílias abaixo vêm com o produto, sob a SIL Open Font License 1.1 (o texto
de cada uma está ao lado), e com elas um recorte da DejaVu Sans só com os símbolos que
as duas não desenham. O `topo.html` as declara por `@font-face`; nenhuma página
pede fonte à rede.

| arquivo | família | versão | eixo | origem | licença |
| --- | --- | --- | --- | --- | --- |
| `SpaceGrotesk-wght.ttf` | Space Grotesk | 2.000 | `wght` 300–700 | `google/fonts`, `ofl/spacegrotesk` | `OFL-SpaceGrotesk.txt` |
| `JetBrainsMono-wght.ttf` | JetBrains Mono | 2.211 | `wght` 100–800 | `google/fonts`, `ofl/jetbrainsmono` | `OFL-JetBrainsMono.txt` |
| `DejaVuSans-simbolos.ttf` | DejaVu Sans, só 13 símbolos | 2.37 | nenhum | `dejavu-fonts/dejavu-fonts`, `version_2_37` | `LICENCA-DejaVu.txt` |

Os dois arquivos são os mesmos que a Forja já guarda em `godot/assets/fontes/`
(23/10/2026). SHA-256:

```
acad6de1fc93436f5c0f1f4137751ef04f1aea3063e7036535970ffcfbd79f72  SpaceGrotesk-wght.ttf
48715a42ec242c21e9f02692891e147d022299a52e48d5e413e1a942193ffeda  JetBrainsMono-wght.ttf
```

O `@font-face` declara os pesos que o antigo `<link>` do Google pedia: 400–700 da Space Grotesk e
400–500 da JetBrains Mono. A mono não declara 600 e 700 de propósito: o negrito da mono continua o
sintetizado de antes, e a letra das abas não muda (com o eixo inteiro, 100–800, quatro abas mudavam
de peso).

## Os símbolos

A Space Grotesk e a JetBrains Mono não desenham alguns símbolos que a tela mostra. Sem eles no
produto, cada computador os tirava de uma fonte do sistema, com outra forma, e onde nenhuma os
tinha saía uma caixa vazia (medido em 21/12/2026 num perfil só com fontes Noto). O
`DejaVuSans-simbolos.ttf` é um recorte da DejaVu Sans 2.37 com estes 13 pontos de código e mais
nada:

| ponto | símbolo | onde aparece |
| --- | --- | --- |
| U+21B3 | ↳ | o extensor e o cabo que sai dele no Mapa das portas |
| U+21BA | ↺ | «Voltar ao padrão» da Experimental |
| U+22EE | ⋮ | o menu de cada extensão e de cada perfil |
| U+25B8 | ▸ | o quadro fechado |
| U+25BE | ▾ | o quadro aberto e o «abrir» do adaptador |
| U+25C6 | ◆ | as notas da Sistema e dos Primeiros passos e o carimbo dos lançadores |
| U+25CB | ○ | o passo por fazer e a atualização na fila |
| U+25CE | ◎ | o alvo de teste da janela da extensão |
| U+25CF | ● | a contagem dos controles |
| U+25D0 | ◐ | a atualização preparada |
| U+25F7 | ◷ | a atualização esperando |
| U+2713 | ✓ | o passo feito e o que está em dia |
| U+27F3 | ⟳ | «Examinar» do Mapa das portas |

A licença é a da Bitstream Vera, com as mudanças da DejaVu em domínio público; ela permite
embarcar e recortar, e o texto inteiro está em `LICENCA-DejaVu.txt`. O `topo.html` declara o
recorte duas vezes, com o nome de cada família da casa e o `unicode-range` só do que ela não
desenha: os 13 na Space Grotesk e 8 na JetBrains Mono, que já desenha ▸ ▾ ◆ ◎ ●. Assim toda
pilha que começa pela letra da casa acha o símbolo sem mudar de pilha, e a forma é a mesma em
todo computador. As duas faces do recorte declaram só os pesos 400–500: o arquivo tem um peso
só, e assim o símbolo no texto em negrito sai engrossado pelo WebKit (com 400–700 ele afinava).

Gerado em 24/12/2026 pelo `pyftsubset` do fontTools 4.55.3, do `DejaVuSans.ttf` 2.37
(SHA-256 `ae7b7855e115a5966d8b1b3f80f254ccc117ec86f9965e202ee2940453837280`):

```
pyftsubset DejaVuSans.ttf --output-file=DejaVuSans-simbolos.ttf --name-IDs='*' --notdef-outline \
  --layout-features='' --no-recalc-timestamp \
  --unicodes=U+21B3,U+21BA,U+22EE,U+25B8,U+25BE,U+25C6,U+25CB,U+25CE,U+25CF,U+25D0,U+25F7,U+2713,U+27F3
```

SHA-256:

```
03e893a3e4401095a8670ccecc24fe7635ebd872f08afb198b2a5ba726e47dc1  DejaVuSans-simbolos.ttf
```

Símbolo novo na tela entra na lista, no `unicode-range` do `topo.html` e no arquivo, gerado de
novo com a soma trocada aqui. A régua `test_todo_texto_de_toda_pagina_se_desenha_com_as_fontes_da_casa`
lê o charset de cada TTF e reprova o símbolo que nenhuma face embarcada desenha.
