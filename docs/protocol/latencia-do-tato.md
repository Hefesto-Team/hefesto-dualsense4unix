# A latência do tato

Quanto tempo passa entre a escrita do relatório de vibração e o motor do DualSense
mexer. Todo ajuste do tato (vibração, luz, som) precisa deste número; sem ele,
«sente atrasado» é opinião. Escrito em 08/10/2026.

## O instrumento

`scripts/ensaios/latencia_do_tato.py` lê o giroscópio do PRÓPRIO controle, pousado e
parado: a vibração do atuador aparece no giro, e o instante em que o giro sai do ruído é
o instante em que o motor mexeu. Não precisa de ninguém segurando o controle, nem de um segundo aparelho.

```
.venv/bin/python scripts/ensaios/latencia_do_tato.py                     # plano e recusas, sem tocar em nada
.venv/bin/python scripts/ensaios/latencia_do_tato.py --medir \
    --transporte cabo --controle P1 --hidraw /dev/hidrawN --movimento /dev/input/eventM
```

O `--movimento` é o nó «Motion Sensors» do MESMO controle do `--hidraw`. Um controle por
vez; repetir por transporte (`cabo`, `radio`) e por controle (P1 a P4).

## Como mede

1. A linha de base é o giro dos 0,2 s ANTES da escrita: o centro (mediana) e a dispersão
   do desvio em relação a ele.
2. O limiar é `max(0,5 °/s, média + 6 desvios)`, nunca zero.
3. O toque é lido quando dois de três quadros seguidos passam do limiar. A latência é o
   instante do primeiro desse grupo MENOS o instante da escrita DAQUELE toque, dentro da
   janela de 150 ms que termina na escrita do toque seguinte, se houver.
4. Sem desvio, o resultado é «nenhum toque lido» e não entra na mediana; zero nunca é
   devolvido no lugar de «não li».

O relógio da escrita é o `time.time()` imediatamente antes do `os.write`, o mesmo
`CLOCK_REALTIME` do carimbo do evdev. O carimbo do giro é o da CHEGADA do quadro ao
computador: no cabo o quadro chega a cada ~4 ms; no rádio, em rajadas, e a latência do
rádio inclui o intervalo do enlace. É a latência que o JOGO enxerga (do escritor ao
primeiro quadro que mostra o motor), não a do firmware por dentro.

O toque de teste é o relatório de vibração do produto: os dois motores com
`COMPATIBLE_VIBRATION` e `HAPTICS_SELECT` no `flag0` e a vibração v2 no `flag2`, como o
`hid_playstation` manda. A háptica por áudio (os canais 3 e 4 no cabo, a ponte `0x36` no
rádio) é outro caminho e não passa por este número.

## O que ele recusa

O instrumento que briga com o produto recusa, não anuncia:

| recusa | rc | por quê |
| --- | --- | --- |
| `HOME` é o lar real | 2 | roda em lar de mentira; no lar real migra o perfil do usuário |
| socket do daemon aceita conexão (o do ambiente ou o de `/run/user/<uid>`) | 2 | o daemon escreve no mesmo hidraw e o relatório dele no meio mediria outra coisa |
| giro da linha de base com pico acima de 5 °/s | 3 | o controle está na mão ou se mexe, não pousado |
| menos de 8 quadros de giro antes da escrita | 4 | não há ruído medido, logo não há medida |

Sem `--medir` nada vai ao aparelho: ele só imprime o plano e o que recusaria agora. Ao
sair, por qualquer caminho, manda o relatório de motor zerado.

## A tabela (preenchida por quem mede no aparelho)

A tabela é o orçamento de que a vibração, a luz e o som dependem. O ensaio imprime a
linha pronta; quem mede cola abaixo, com a data. Nenhuma linha foi medida na árvore de
desenvolvimento: a árvore não toca o aparelho.

| transporte | controle | toques lidos | mediana | p95 | máximo |
| --- | --- | --- | --- | --- | --- |

Datas e condições de cada linha vão em nota abaixo da tabela quando for preenchida
(8 de outubro de 2026: ainda sem linha).

## A sincronia com a TV

A tabela acima é da escrita ao motor. A tabela não diz se o controle chega antes ou depois do som da
TV, e nenhuma tela diz «sincronizado» antes desta medida. No papel, sem filas nem firmware, são
cerca de 127 ms nos dois transportes; o atraso da TV é desconhecido e não há compensação no
código. Nenhum ajuste de atraso entra antes do número: se o controle chega depois da TV, atrasar
não resolve e a cura é cortar a latência da cadeia; se chega antes, é outra conversa.

`scripts/ensaios/a_sincronia_com_a_tv.py` junta as duas pontas do MESMO clique. Cada clique tem um
carimbo (`time.time()`), tirado quando ele sai para o HDMI e para o controle pelo mesmo fluxo. O
som da TV é gravado pelo microfone de OUTRO DualSense parado perto da TV; o instante em que o som
sai do ruído, menos o carimbo e menos a latência declarada do gravador, é o atraso da TV. O tato
sai do giro do controle que toca, gravado do nó «Motion Sensors» dele durante os mesmos cliques
(um JSON de quadros `[t, x, y, z]`): o primeiro desvio, pelo método do giroscópio acima, MENOS o
carimbo DAQUELE clique. As duas pontas contam do mesmo carimbo; a tabela acima, da escrita do
relatório ao motor e com o daemon parado, deixa de fora o caminho do som do jogo até a escrita e
não entra nesta conta. A diferença `tato - TV` positiva diz que o controle chega depois da TV.

```
.venv/bin/python scripts/ensaios/a_sincronia_com_a_tv.py --estado estado.json \
    --carimbos carimbos.json --gravacao tv.wav --inicio-da-gravacao <time.time()> \
    --latencia-do-gravador-ms <ms> --giro giro.json --transporte cabo --controle P1
```

Recusas (rc 2): sem a latência do gravador declarada; com jogo aberto no estado do daemon, pela
Steam ou por outro lançador (o sinal de jogo); quando o estado não sabe dizer se há jogo; com menos de dois
controles ligados; sem o estado. O instrumento só lê arquivos: nunca fala com o daemon nem
escreve no aparelho. Medir a cadeia do gravador antes (um clique de latência
conhecida pelo mesmo microfone) é o passo zero: o número declarado vem desse passo.

Roteiro no aparelho, com a máquina livre de jogo: trinta cliques por linha da tabela, no cabo e no
rádio, com e sem ponte em regime, mediana e p95; depois a medida de um controle com os outros três
tocando, em dois e dois e em quatro rádios, com máscara DualSense e Xbox, porque a ponte cheia
pode atrasar quem divide o adaptador. O alto-falante do controle se mede pela mesma conta: o
clique vai ao alto-falante em vez do HDMI, o mesmo microfone grava, e a linha leva
`--condicao alto-falante`. O emissor do clique (o mesmo carimbo no HDMI e no fluxo do Som no
corpo) e a gravação do giro em JSON ainda não estão na árvore: quem mede os monta antes da
primeira linha. Quem mede cola a linha abaixo, com a data.

| transporte | controle | condição | cliques lidos | TV (mediana / p95) | tato (mediana / p95) | tato - TV (mediana / p95) | leitura |
| --- | --- | --- | --- | --- | --- | --- | --- |

Nenhuma linha foi medida na árvore de desenvolvimento (29 de novembro de 2026: sem linha).
