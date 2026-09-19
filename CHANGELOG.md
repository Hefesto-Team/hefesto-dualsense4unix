# Changelog

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/).
Segue [SemVer](https://semver.org/lang/pt-BR/).

## Versionamento — o que cada número exige

Esta seção é a **fonte canônica do critério de release**. A versão em si mora no
`pyproject.toml` (`[project].version`), e `scripts/check_version_consistency.py`
é quem a espalha pelos doze alvos versionados; o que está escrito aqui é o que
autoriza subir de série, não onde o número é editado.

O critério é **dela**, respondido em 15/08/2026 (decisão **V-A** de
[`docs/process/2026-08-15-AS-DECISOES-RESPONDIDAS.md`](docs/process/2026-08-15-AS-DECISOES-RESPONDIDAS.md)),
literal:

> *"vira 0.9.5 quando mapearmos tudo, construirmos todos os canais e concluirmos
> todas as sprints em aberto. após isso vamos ir jogando e ajustando os
> probleminhas de layout que surgirem. com duas semanas sem novas sprints
> teremos a versão 1.0. até lá vamos lançando 0.9.x.x"*

| marco | o que exige para ser publicado |
|---|---|
| `0.9.x.x` | lançamentos contínuos no caminho — é a série de hoje |
| `0.9.5` | mapa de canais completo **+** todos os canais construídos **+** nenhuma sprint aberta |
| `1.0.0` | **duas semanas sem sprint nova**, contadas depois da `0.9.5`, jogando e ajustando layout |

> **Nota de 24/08/2026 — a tabela acima virou uma escada de cinco degraus.**
> Ela pediu: *"me ajuda a fazer a escadinha de releases pra mim .95 quando
> terminarmos a bancada do specs em bt, 96 terminarmos todas as sprints e
> tal...e depois?"* A escada está em
> [`docs/process/2026-08-24-A-ESCADA-DE-RELEASES.md`](docs/process/2026-08-24-A-ESCADA-DE-RELEASES.md)
> e **substitui** as duas últimas linhas desta tabela. Nada aqui se apaga: os
> números continuam sendo dela, e o motivo da troca é medido.
>
> **Por que a linha da `0.9.5` foi partida.** Ela junta três eixos independentes
> — mapa, canais e sprints — e por isso qualquer um atrasa os outros dois. A
> própria frase dela de 24/08 já os separa. Na escada nova, `0.9.5` é só o
> rádio parar de mentir (a bancada de BT), `0.9.6` é a fila de sprints acabar, e
> os canais construídos ficam distribuídos onde cada um é medido.
>
> **Por que o contador da `1.0.0` mudou.** *"Duas semanas sem sprint nova"* é
> inalcançável por construção nesta casa: em **31 dias de projeto nasceu sprint
> em 30 deles**, o maior intervalo já observado foi de **um dia**, e a média é de
> **9,3 sprints por dia**. O contador mede vazão de agente, não qualidade de
> produto — enquanto houver agente lendo código, haverá sprint nova. **As duas
> semanas continuam sendo dela**; o que muda é o que se conta dentro da janela:
> *sprint nascida da voz dela* (marcador já em uso, 51 arquivos hoje), cujo maior
> intervalo observado é de **quatro dias**. É o único dos dois números que cai
> quando o produto melhora. Aguarda a palavra dela (pergunta **P3** do documento
> da escada).

O critério anterior — *"ver funcionando num PC novo"* — **não vale mais**. Ele
foi substituído, não contrariado: *"nenhuma sprint aberta"* e *"duas semanas sem
sprint nova"* são contáveis nos índices de `docs/process/sprints/`; *"PC novo"*
não era, e por isso nunca fechava.

**A quarta casa.** A série `0.9.4.x` tem quatro componentes, que o SemVer não
tem. A canônica é a de quatro (`0.9.4.2`); quem precisa de SemVer estrito recebe
a tradução `0.9.4+2` — *build metadata*, que **não conta na precedência** e por
isso ordena igual à `0.9.4`, que é o que a série significa. `-2` seria
*pre-release*, ordenaria **antes** da `0.9.4` e inverteria a história. A régua é
`versao_para_cargo()`, em `scripts/check_version_consistency.py`; o defeito que a
fez nascer está na `QUATRO-COMPONENTES-02`, logo abaixo.

## [Unreleased]

### MIC-DA-MESA-ELEICAO-01 (01/09/2026) — o botão do microfone ELEGE, em vez de calar

Decisão dela: *"Se eu apertar o botão físico mic do controle e ele acender,
significa que eu quero que o canal de áudio do microfone seja o controle. O
botão de silenciar é confuso e mexendo com ambos os canais de áudio é péssimo."*

#### Adicionado

- **Eleição de microfone por controle** (`integrations/eleicao_de_microfone.py`):
  apertar o botão do mic torna o canal de captura DAQUELE controle o microfone
  padrão do sistema. Ela guarda o padrão anterior, confere que o alvo se
  sustenta ANTES de escrever, e **relê o ATIVO** — só declara sucesso se o
  ativo relido for o alvo (o WirePlumber não honra nó sem porta usável e
  reelege sozinho).
- **O caminho de volta**: controle eleito que fica mudo, cai do rádio/cabo, ou
  perde a ponte devolve o microfone à melhor fonte elegível. Quando não há
  nenhuma — o caso desta bancada hoje —, **não elege nada e diz por quê**, em
  vez de cair no `.monitor` do sink.
- **A borda do mic COM ENDEREÇO**: tópico `EventTopic.MIC_DA_MESA`
  (`{uniq, mudo, seq}`) e o subsistema `daemon/subsystems/mic_da_mesa.py`. O
  `hid-playstation` consome o botão e ele não vira evdev; a identidade vem do
  fd de cada handle, não do report.
- **IPC `mic.led.set {aceso: bool|null, uniq?}`** e as ações de CLI
  `hefesto mic led-on | led-off | led-release`. `null` DEVOLVE a posse do
  `common[8]` ao kernel — a devolução já existia e **não tinha um único
  chamador de produção**.
- **`--fonte-se-sustenta` e `--melhor-fonte-elegivel`** no
  `scripts/fix_wireplumber_default_source.sh`, que é o dono do critério de
  "fonte de captura que se sustenta". O lado Python consulta, nunca reimplementa.

#### Mudado

- **O LED do microfone INVERTEU de significado: aceso = este mic está VIVO.** O
  contrato do byte não mudou; quem decide o argumento é o chamador. Acender não
  muta nada — `common[8]` e `common[9]` têm bits de autorização diferentes, e
  **esta leva não escreve uma linha no `common[9]`**: as três recusas medidas
  (BT-E-VPAD-01, MIC-BT-DONO-01, MIC-DOIS-DONOS-01) continuam inteiras.
- `set_mic_led` passou a aceitar `uniq`. Sem ele, escrevia em TODOS os handles
  **e zerava o campo `mic_led` dos overrides por-uniq dos outros** — numa mesa
  de quatro, a borda do Jogador 2 apagava o estado dos outros três.
- `mic_button_toggles_system` continua sendo o interruptor de "o botão é nosso",
  mas o que ele liga mudou: eleição, não mute. Os textos que o descrevem foram
  reescritos no mesmo passo.
- `escolher_fonte`/`CasamentoUSB`/`sufixo_da_ponte_bt` desceram de `app/` para
  `integrations/fontes_de_captura.py` (o daemon não importa nada de `app/`),
  com reexportação no lugar antigo. O prefixo `hefesto_dualsense_bt_` tinha
  DOIS donos e agora tem um.

#### Corrigido

- **O byte de estado de áudio era lido SEM disciplina.** Vinha de
  `self.states[54]`, o report já digerido pela pydualsense, que não confere CRC,
  nem report id, nem o `INPUT_FLAG_AUDIO` — e com a ponte de mic por BT de pé o
  Opus cai exatamente ali (PS-PRESO-01). Agora quem lê é `extract_jack_status`.
- **O LED do PERFIL não acendia um único byte.** `apply_output_defaults` chamava
  `setMicrophoneLED` cru, o que só mexe no espelho: `_mic_led_desejado` ficava
  `None` e `_build_common` apagava o bit de autorização. O mesmo campo pelo
  `apply_output_for` acendia — dois caminhos, um deles mudo.
- **A tela anunciava que o controle recém-caído estava no ar.** Sem a chave
  `audio` no `state_full`, `bool(None)` virava `False` e o selo pintava ATIVO.
  Agora há um terceiro estado, nos DOIS pintores, e o dublê da suíte parou de
  trazer o default falso (era ele que impedia o portão de morder).
- **Uma eleição podia virar uma INSTALAÇÃO.** O
  `fix_wireplumber_default_source.sh` trata argumento desconhecido como aviso e
  mantém `MODE=install`: chamá-lo com uma flag que ele não conhece **roda o
  instalador e reinicia o WirePlumber**. Como o script instalado pode ser mais
  velho que o pacote, o lado Python passou a conferir que ele conhece a flag
  antes de invocar.

#### Sabido e NÃO entregue

- **O LED não acende em Modo Nativo** — ali o dono do output é o jogo. A
  ELEIÇÃO funciona nos dois modos (a leitura acontece antes do gate); o aviso no
  plástico, não.
- **Quatro microfones PADRÃO ao mesmo tempo não existe** — `get-default-source`
  devolve um nome só. Quatro canais vivos, sim; quatro padrões, não.
- **O ensaio de bancada do `common[9]` zerado** precisa de um toque dela, e
  `luz.led_microfone` segue `inferido-do-codigo` até ele acontecer.
- **A colisão do nome curto na ponte BT** continua aberta, com régua
  `xfail(strict=True)` registrando o vermelho.

### A leva da madrugada de 25/08 — vinte e duas frentes, e o que apareceu quando elas se encontraram

**164 commits, 278 arquivos.** Ela saiu por sete horas e delegou: *"aja como PO e
orquestrador… conto contigo"*. O que segue é o que fechou, o que ficou aberto, e
os erros que a integração encontrou — inclusive os de quem coordenou.

#### Três defeitos VIVOS na máquina dela

- **A cura HARM-16 estava desarmada.** Um clique em "Parar" e ela virava no-op
  **pelo resto da sessão** — o controle podia ficar vibrando ao sair de um modo.
  A guarda de `zero_motors_on_mode_exit` exigia `rumble_active is None`, e
  `rumble.stop` gravava `(0, 0)`, que também não é `None`.
- **A troca de perfil por jogo estava cega.** O detector escolhia `xlib` sempre
  que havia `DISPLAY`, e numa sessão Wayland com XWayland morto **não havia
  saída** — a cascata que o COSMIC atende ficava ao lado, nunca tentada. Junto,
  o `healthy` mentia em DOIS lugares: a Onda 0 curou um em 24/08 e o segundo
  seguia 40 linhas abaixo, intocado.
- **O `doctor.sh` mentia sobre a própria cura**, afirmando em verde que *"o jogo
  só vê o vpad"* com `evdev` e `joydev` do mesmo controle abertos.

E um quarto, que a suíte revelou: **um gesto na aba Teclado apagava do perfil
dela três atalhos que a lista nunca mostrou.** A escrita substituía o rascunho
pela tela; hoje funde.

#### O que nasceu

`integrations/mapa_das_portas.py`, `arranjo_da_mesa.py` (o motor do arranjo,
portado do mockup com **114 testes de equivalência** que rodam o original em
`node`), `entradas_do_gabinete.py` (sabe quais entradas USB existem — inclusive
as **vazias**), `lugar_declarado.py` (grava no `maquina.json` **sem o daemon**),
`app/actions/contrato_da_mascara.py`, e a infra de execução: `scripts/portoes.sh`
(24 portões numa peça), `bancada.sh`, `costurar.sh`, `check_colisao_de_sprints.py`.

#### Réguas que não mediam o que prometiam

- **Uma frase de tela desligava um portão.** A varredura contava toda palavra de
  toda string como "despacho", e um agente **silenciou o portão sem querer**
  escrevendo o nome de um símbolo numa mensagem de erro. E a cura passava nos dois
  estados: **nenhum teste a protegia**.
- **O portão `casa-sabe` roda no CI e ficou vermelho no `dev` por horas** — pela
  mesma causa que o `validar-caducos.py` cometeu antes: portão do CI que não está
  no bloco local. O `portoes.sh` ganhou runner `pytest`.
- **19 lápides caducas** declaravam "sem caminho hoje" sobre módulos que a
  produção passou a alcançar; **51 promessas novas** entraram declaradas, com
  onde o caminho se perde e o que o fecha.
- **O piso do emblema de testes nunca foi verdadeiro:** repintado para 12.000 em
  25/08 às 02h52, quando a contagem real era 10.346. Foi para 10.000, com a folga
  de 10,7% que os dois precedentes desta casa usam.

#### Regras novas, e as três nasceram de estrago medido

- **R5 — a mordida é destrutiva enquanto dura.** Entre arrancar a cura e devolvê-la
  a árvore está inválida; dois agentes na mesma árvore produziram um commit com os
  testes e **sem o produto**. O worktree isola o índice do git, não a árvore.
- **R6 — a árvore dela fica em `dev`.** Quem coordena integra em árvore própria:
  trocar a branch da principal fez um mockup **sumir do disco na frente dela**.
- **A suíte inteira não termina com seis frentes em voo** — parou nos 13% com
  `load average` 6,7. Os portões decidem a integração; a suíte roda no fim.

#### Erros de quem coordenou, corrigidos e escritos

- **Decidi o microfone no rádio sem ler as specs.** O mapa de canais registra,
  medido, que ele *"nasce desligado por opt-in — privacidade e banda"*, e a prova
  dela era um print do **cabo**. A decisão voltou a ser dela.
- **Passei premissas caducas a três agentes** — um campo que não existe mais desde
  23/08, e dois módulos que não existem. Os três mediram e me corrigiram.
- **Escrevi uma receita de mordida que não mordia.** O conferente refez e provou.

#### O que ficou para ela

A **bancada inteira**: o hub USB dela saiu do barramento às 02:36 (ela confirmou
que o cabo está fora) e `/sys/class/bluetooth/` ficou **vazio** — nenhuma medição
de rádio foi possível a noite inteira. Toda tarefa que dependia disso está
registrada com o comando exato. E o **carimbo D3** de todo texto novo de tela.

### A leva de 23/08 — a aba Configurações passa a responder, e a cor por rádio ganha causa

A aba nasceu em 22/08 sabendo declarar e sem saber dizer o que fez com a
declaração. Esta leva fecha esse silêncio, e traz do rádio a medição que
transforma a hipótese mais antiga da cor do plástico em fato.

> **Redação PROVISÓRIA.** As frases novas de tela desta leva — a marca do rodapé
> e os três botões do diálogo de fechamento — são classe estrutural e **esperam o
> olho dela** ([PROVA-DE-TELA-01](docs/process/sprints/arquivados/2026-07-27-PROVA-DE-TELA-01-dez-minutos-de-olho-antes-de-qualquer-leva.md)).
> O que está no código hoje é a redação de trabalho, não a definitiva.

#### Adicionado

**A marca de pendência no rodapé**, e ela acende **no clique** — não só na troca
de aba. Nada na tela distinguia "declarei e não apliquei" de "está tudo
gravado". Dono único do estado: `_maquina_pendente`, a mesma fonte que o portão
do fechamento lê — dois donos do mesmo estado é cicatriz que esta casa já pagou.

**Fechar a janela com declaração pendente passa a perguntar.** Três botões —
**Cancelar** (o padrão, porque um Enter distraído nunca pode custar edição não
salva), **Fechar sem aplicar** e **Aplicar e fechar**. Só no ramo que
**encerra**: quando a janela vai para a bandeja o rascunho sobrevive, e
perguntar ali seria ruído. Com o Hefesto desligado o "Aplicar e fechar"
**não fecha** — a recusa segura a janela e o motivo vai para o rodapé, senão o
botão seria idêntico ao "Fechar sem aplicar" e a declaração morreria com o
processo.

**O "Não sei" voltou a ser alcançável** nos três seletores que não o tinham:
**Orçamento** (4 → 5 botões), **Cor do plástico** (7 → 8) e **Botões do
aparelho** (2 → 3). Um grupo de rádio ignora o clique no botão já afundado —
sem o botão do "não sei" não existia gesto para desfazer, e a salvaguarda 1 da
[D-A1](docs/process/sprints/2026-08-21-ABA-CONFIGURACOES/DECISOES-ABERTAS.md)
(*"todo campo nasce em 'não sei', e 'não sei' é resposta válida"*) estava
cumprida pela metade: valia no nascimento e não no arrependimento.

**Três instrumentos**, e os três são autocontidos — zero rede, zero CDN, zero
fonte web, abrem com duplo clique:

- `scripts/gerar-painel.py` → `painel.html`, o irmão do `specs.html`: aquele
  responde *"o que o aparelho entende, por qual canal"*; este, *"onde o projeto
  está"*. **80 ms**, e separa **rápido** (censo de sprints, o CSV, o git — roda
  sempre) de **caro** (suíte, `mypy`, portões pesados — cache com carimbo de
  idade, e número velho aparece apagado e datado, nunca como se fosse de agora).
  Os números do mapa de canais não são recontados: ele importa as funções do
  `gerar-mapa.py`.
- `scripts/paleta_da_casa.py` — a paleta com **dono único**, dividida com o
  `specs.html`. Duas cópias do mesmo hexadecimal divergem no dia em que alguém
  corrige uma delas.
- `scripts/hooks/pre-commit` + `scripts/instalar-hooks.sh` — **166 ms**:
  regenera o painel e **bloqueia** quando o `specs.html` diverge do CSV.
  Deliberadamente não roda a suíte nem o `mypy`: gancho de sete minutos é gancho
  que a pessoa desliga, e gancho desligado protege menos que nenhum. Rode
  `bash scripts/instalar-hooks.sh` uma vez depois de clonar.

#### Alterado

**O "Aplicar" da aba Configurações responde, numa linha só.** Antes: no sucesso
o rodapé calava, e no fracasso a frase *"o Hefesto está desligado — não gravei o
que você declarou"* era escrita e apagada no mesmo tique, pelo toast final do
próprio Aplicar. Agora a frase da declaração viaja até esse toast e sai colada
ao resultado, consumida na primeira frase que sair — senão ela reapareceria no
Aplicar seguinte.

**Os seletores do card de aparelho externo saíram da classe compacta: +78 px por
card** (364 → 442 px). A medição que pôs a classe ali continua valendo
(02/08/2026: o seletor segmentado pede 67 px contra os 34 px de um botão comum,
e a diferença é só padding) — não foi ela que caducou. O que a derrubou foi uma
medição nova: este era o único ponto da aba com **duas gramáticas de seletor ao
mesmo tempo**, e a aba saía com **cinco** alturas de botão (22/24/26/32/38 px)
contra **uma** das abas Início e Perfis. Sem a classe são três. Altura se
recupera com rolagem; gramática visual quebrada, não. A classe segue no tema e
segue em uso no `controller_card.py`.

**As dicas das cinco seções quebram em vez de atravessar a janela.** `xalign` e
`halign` não são a mesma coisa, e faltar o segundo torna o `max_width_chars`
inerte: medido com a janela em 1868 px, os onze rótulos de apoio da aba saíam
com **1818 px cada um** — frases de ~215 caracteres numa linha só, de borda a
borda. Com o `halign`, elas quebram na largura que o rótulo pede (~92
caracteres).

#### Corrigido

**O medidor de rádio não afirma mais "Folgada" com o Hefesto desligado.** Sem
resposta do daemon a barra fica em zero, e zero pinta **verde**: a tela do
daemon fora do ar era byte a byte a de um rádio vazio — "Folgada", em verde,
"0/1600" —, e quem entrava na aba para diagnosticar rádio cheio lia "está
folgado" e ia procurar o defeito no controle. Agora a palavra é **"Não sei"** em
laranja, o selo cala junto (`— · o daemon não respondeu`) e o texto acessível da
trilha diz o mesmo.

**A seção "Os controles" volta a se atualizar ao reentrar na aba.** Faltava
desde que a seção nasceu: o código dela afirmava que o mapa `_REFRESH_POR_ABA`
procurava o nome, e o mapa não o tinha. Com o daemon parado a seção nascia
dizendo "O Hefesto está desligado…", e religar o daemon e reentrar na aba **não
mudava nada** — nenhum outro gatilho a redesenha. Medido na bancada: 97 → 139
rótulos com os dois DualSense reais.

**Um campo inválido no `maquina.json` não apaga mais as outras declarações —
na gravação.** Antes, um único `ambiente` fora do catálogo levava junto mesa,
controles e orçamento. O estrago agora para no campo ruim, e os bytes recusados
vão para `maquina.json.invalido`. **A leitura continua tudo-ou-nada** e está
aberta: ver
[CONFIGURAÇÕES-FECHA-01](docs/process/sprints/arquivados/2026-08-24-CONFIGURACOES-FECHA-01-o-aplicar-que-nao-responde-e-o-campo-que-apaga-o-arquivo.md).

**A cor do plástico por rádio NÃO funciona, e a causa é o firmware do
controle.** *(NOTA DATADA — 29/08/2026: esta conclusão foi REFUTADA em
27/08/2026. Não era o firmware: era a semente do nosso CRC — `0xA3` no lugar de
`0x53`. Com a semente certa o controle respondeu por rádio e devolveu a cor. A
captura `btmon` descrita abaixo continua real; a leitura que se fez dela é que
estava errada. O registro fica porque é o log do que esta casa acreditou em
23/08.)* Medido em 23/08/2026 com captura `btmon` nos dois DualSense desta
bancada, com e sem CRC: o `SET_REPORT` sai **inteiro** no canal de controle
L2CAP (TX 65 bytes) e o **controle** responde `HANDSHAKE 0x04`
(`ERR_INVALID_PARAMETER`) em ~5 ms. Não é o BlueZ, não é o uhid, não é o kernel.
A régua foi validada antes: `GET_FEATURE 0x20` no mesmo canal e no mesmo
instante responde em ~6 ms. A hipótese de 15/08 virou medida, e o fato errado
saiu de oito arquivos. Consequência de produto: pelo rádio a lista de cores do
card **é** a resposta, e não um remendo até alguém consertar a leitura.

### A leva de 22/08 — a aba Configurações, e o que o produto não tem como medir

As dez abas de hoje operam sobre o que o produto **mede**: quantos controles,
qual bateria, quantos hertz o giroscópio entrega. Existe uma classe inteira de
informação que muda o comportamento e que nenhuma dessas fontes carrega — onde o
adaptador está fisicamente, se há um hub no caminho, para que serve o rádio da
porta ao lado. Nada disso é observável, e tudo isso é declarável.

O teste de admissão de qualquer controle nesta aba é uma pergunta só: *o Hefesto
conseguiria descobrir isso sozinho?* Se sim, o lugar não é ali — é o que a impede
de virar gaveta de tranqueira.

#### Adicionado

**A décima primeira aba, com cinco seções.** Cada uma responde algo que nenhuma
tela respondia:

- **"Está tudo certo?"** — o diagnóstico que só existia no terminal responde em
  uma linha, com selo e cinco conferências (economia de energia dos adaptadores,
  energia das portas, pareamentos salvos, suporte ao controle, vizinhança das
  portas). **Sudo-zero**: o que exigiria root vira "não deu para conferir", nunca
  vermelho. Nenhuma mensagem do terminal chega à janela — elas carregam `sudo` e
  carregam endereço de rádio, e esta tela é fotografada e versionada. Selo verde
  não convive com linha vermelha: um problema derruba o selo, e um "não sei" já
  impede o verde.
- **"Os controles"** — um card por aparelho, com a borda na cor do plástico. A
  leitura da cor saiu de `scripts/ensaios/` e entrou no produto: o código vem no
  serial de fábrica, lido **pelo cabo, e só por ele** — por rádio o próprio
  controle recusa o pedido (medido em 23/08/2026, na leva acima; *refutado em
  27/08/2026 — era o nosso CRC, ver a nota datada acima*). O modo de um não-Sony
  (D-input, X-input, Switch, Apple) é **deduzido e mostrado**, nunca declarado.
- **"A mesa"** — os adaptadores com a posição lida do barramento (porta, painel
  do gabinete, hub), os rádios que dividem os 2,4 GHz, e as duas únicas perguntas
  que barramento nenhum responde: altura da antena e linha de visada.
- **"Orçamento"** — Economia, Balanceado, Máximo e Auto como teto da mesa
  inteira, e não mais só um seletor da aba Rumble.
- **"A janela"** — tamanho do texto, ambiente da área de trabalho, e o ícone da
  barra do sistema, que **para de sumir calado**: quando ele não sobe, a seção
  diz o que fazer (a extensão no GNOME, o applet "Área de status" no COSMIC).

**`maquina.json` — a camada de configuração que não é de perfil.** Este projeto
não tinha onde guardar o que vale para a MESA: havia `profiles/` (por jogo,
trocado a cada alt-tab), alguns arquivos-flag, e nada global. Onde o adaptador
está não é do jogo, é da casa. Schema com `version: Literal[1]`, todo campo
nascendo em `None`, e **gravação por fusão parcial** — as cinco seções gravam
pelo mesmo gesto, e sem a fusão a última a escrever apagaria as outras quatro.
Arquivo de uma versão futura não é lido nem sobrescrito. Método novo no IPC:
`machine.declare`.

**O medidor de ocupação do rádio**, e ele diz na tela de onde vem cada número.
Uma barra por adaptador, com **Folgada** até 60%, **Apertada** até 85% e
**Cheia** acima — nunca vermelho, porque rádio cheio é reversível. O denominador
é aritmética da especificação do Bluetooth (1.600 fatias por segundo) e a barra
carrega o selo `derivado da especificação` para dizer isso; o numerador usa as
taxas do A/B de 25/07. Medir ao vivo seria pior: dois DualSense no mesmo
adaptador entregaram 381,5 e 191,4 Hz **com a mesa folgada**, e o envelope de um
dia foi de 157,8 a 402,9 Hz. A barra fala de ocupação e nunca de culpa — e, sem
resposta do daemon, ela não fala: diz "Não sei" (ver a leva de 23/08, acima).

#### Alterado

**O orçamento é teto, não troca.** Escolher Economia não desliga nada e não apaga
ajuste nenhum: o jogo pede, a aba de origem manda, e o valor chega ao controle
limitado. Voltar para Balanceado devolve tudo como estava. O dono único do valor
efetivo é o orçamento; a aba de origem só exibe.

**A tabela de consequências tem uma linha, e o desenho prometia cinco.** A
vibração é a única com ponto de aplicação de verdade. Escrever "limitado a 25%
pelo orçamento" na Lightbar sem ninguém limitar nada seria a tela mentindo — e a
própria tela diz que gatilhos, barra de luz, microfone e giroscópio entram quando
ganharem esse ponto.

**A aba é diferida**: clicar num seletor marca o rascunho, e quem grava é o
**Aplicar** do rodapé. A fita "Ajustes vão para:" fica inerte ali — o que se
declara vale para a mesa inteira, não para um controle. **Só esmaecida, sem
rótulo ao lado** (decisão dela, 23/08/2026): a explicação escrita no cabeçalho
empurrava altura e largura, cobria o subtítulo e deixava a aba mais larga que as
outras dez.

**As capturas passaram a ser onze**, e a Configurações ganha uma segunda foto,
esticada até a altura que a página pede: ela é a única aba que não cabe em
1080px, e a foto cortada mostraria quatro seções e meia.

#### Corrigido

**Economia é 30%, não 40%.** O produto entrega 30% e a aba Rumble já dizia isso
na tela; o desenho da leva e o inventário de dicas diziam 40% em três lugares. O
dono do número é o código.

**O Auto nunca amplifica.** O desenho prometia *"controle no cabo joga em
Máximo"*; desde 11/08/2026 ele lê bateria e só desce — acima de 50% joga inteira,
entre 20% e 50% cai para 70%, abaixo de 20% cai para 30%.

**A seção "A mesa" não gravava nada, e o comentário dizia que era esperado.**
CONFIG-02 escreveu o gesto de declarar com um `TODO(CONFIG-03)` dentro — *"a
camada de persistência de mesa não existe"* —, e CONFIG-03 nasceu no mesmo dia.
O TODO sobreviveu à cura que esperava: altura da antena e linha de visada
morriam ao fechar a janela, sem uma linha avisando. Agora as duas vão para o
`maquina.json` pelo "Aplicar" do rodapé, como as outras seções.

**A coluna "O que é" dos rádios vizinhos.** `RadioDeclarado.tipo` também nasceu
em CONFIG-03 e ficou sem tela nenhuma — a outra metade do mesmo defeito. O
kernel classifica pela **classe da interface** (`03/01/01` é teclado,
`03/01/02` é mouse), e a coluna nasce lida daí; o seletor fica para quem o
fabricante declinou de declarar (classe `ff`), e para ela corrigir o que o
kernel errou.

### A leva de 22/08 — quatro defeitos que a aba nova fez aparecer

Construir a aba obrigou a reler os ganchos, o rascunho e o install inteiros.
Quatro coisas que já estavam quebradas ficaram visíveis, e nenhuma delas é da
aba nova.

#### Corrigido

**O carimbo de ponte sumia a cada "Salvar Perfil".** `Profile.ponte` registra
qual ponte já funcionou naquele jogo — é o que faz a escada parar em vez de
recomeçar do primeiro degrau, e recomeçar significa recriar o vpad com o jogo
aberto. `to_profile` reconstruía o perfil do zero e deixava o campo de fora: o
gesto mais banal apagava o que o produto tinha aprendido sozinho. Agora o
rascunho o TRANSPORTA (sem escritor em aba nenhuma), o rodapé tem um degrau de
disco para o save por cima de outro perfil, e quem ESTREIA — inclusive o
"Duplicar" — nasce sem carimbo, porque ainda não confirmou nada.

**O gate do microfone era por seção, e mandava opinião que ninguém deu.**
Arrastar o volume levava junto o `button_toggles_system`, que nenhuma superfície
escreve — o valor que viajava era o default de fábrica, e do outro lado ele
sobrescrevia a config viva do daemon. Agora o campo nasce "sem opinião" e só
viaja quando alguém o escolhe.

**Duas telas desenhavam o arquivo de ontem.** A caixinha do Steam Input tem dois
escritores fora da aba Perfis (o botão "Este jogo não funciona" e a CLI) e só se
sincronizava ao abrir o editor — numa caixa que mentia "desmarcada", o primeiro
clique marcava de novo em vez de tirar. O interruptor do teclado ganhou um
segundo escritor no dia em que o gesto PS + R3 passou a ligar o teclado em
processo. As duas passam a reler ao entrar na aba.

**As regras udev 82 e 83 eram enfeite em quem instalou por pacote.** Elas só
existem para chamar um alvo pelo `RUN+=`, e o alvo não viajava em empacotamento
nenhum: a 83 mandava iniciar uma unit inexistente a cada conexão Bluetooth, e o
salva-vidas de bonds nunca gravou uma linha para essas pessoas. O passo que o
instalava ficava depois do `exit 0` do ramo dos formatos. Agora o alvo entra por
onde a regra entra, as duas regras carregam um `TEST==` do próprio alvo — regra
órfã fica inerte em vez de falhar por device — e o `doctor.sh` avisa quando isso
acontece.

### A leva da madrugada de 22/08 — o Ficticio07, e o que ele revelou

Ela abriu o Ficticio07 para conferir um engasgo e voltou com duas queixas. A
segunda é a que muda o produto: *"o perfil do ficticio07 não tá aplicando as
features das abas que eu seto e clico em salvar, como as abas de rumble,
gatilhos e deve ter outras"*.

#### Corrigido

**O lançamento ATIVA o perfil, e não arma duas seções.** Nenhum elo estava
quebrado: o perfil gravava certo, o `match` casava, a ativação sabia aplicar
tudo. O daemon tinha o appid e o perfil na mão e aplicava **duas seções de
oito**; gatilho, luz, vibração, som e microfone esperavam o autoswitch, que
espera a classe da janela — e ela respondeu `unknown` por 21 minutos com o jogo
aberto. Agora a ativação acontece no lançamento, com o appid na mão.

**E na allowlist do Steam Input também**, que era onde estava o Ficticio07. O
código dava `return` antes de tudo; a decisão dela é que permitir a allowlist
faz o Hefesto **continuar funcionando**, com as features que ela marcou. O que
a allowlist pula é a disputa pelo controle — máscara, grab, vpad —, e o portão
prende as duas metades.

**Ausência de notícia não é notícia.** O relatório da ativação nomeava quatro
seções e **nunca citava gatilho e luz quando davam certo** — só quando a trava
manual os silenciava. O teclado não aparecia nunca. Agora as três entram, e o
teclado com os três estados distintos (`aplicado`, `ignorado_sem_device`,
`falhou`). Medido no daemon dela, antes e depois.

**A seção "A mesa" não gravava nada.** O `TODO(CONFIG-03)` sobreviveu à camada
que esperava, nascida no mesmo dia. Altura da antena e linha de visada morriam
ao fechar a janela, sem uma linha avisando.

**A aba Configurações tinha três jeitos de salvar e só um estava escrito na
tela.** Duas seções acumulavam calado, uma gravava na hora e também calava.
Agora cada uma diz o que faz com o clique, com portão que deriva a resposta do
código.

#### Aberto, e é dela

**O engasgo não tem causa medida.** Caíram com régua: sniff e link policy (não
há controle no rádio), autosuspend USB, keepalive, storm `-71`, perfil de
energia e ociosidade do COSMIC. O canal ficou em **250,0 Hz constantes por 60
segundos com o controle parado**, o que mata a família "economia de energia".
Falta frametime dentro do jogo, e isso precisa da tela dela.

**Não existe tela para ver nem escolher o Proton por jogo** — o produto pina
todos numa versão só.

O diagnóstico inteiro, elo por elo, está em
`docs/process/sprints/arquivados/2026-08-22-ELO-MUDO-01-o-ok-que-nao-sabe-dizer-nao.md`.

### Instrumentos que a mesma madrugada endureceu

**O portão da promessa sem caminho mede alcance por GRAFO de import**, a partir
dos pontos de entrada declarados, e não mais por "existe algum chamador".
Corrente fechada em si mesma e colisão de nome entre módulos deixaram de passar:
33 acusados viraram 60, e os 27 novos entraram nos registros de lacuna com razão
datada.

**A suíte ganhou o portão que faltava contra sujar o kernel.** Entre a
descoberta (04/08) e a cura (20/08) foram dezesseis dias em que 1289 nós de
teclado virtual nasceram num único dia e derrubaram a tela cheia dela.

**Três portões acusavam quem fazia a coisa certa**, e os três foram corrigidos:
um congelava a lista de módulos traduzidos com `==` onde a própria mensagem
dizia que ganhar é bom; outro dependia de um defeito do gerador para ter objeto;
o terceiro reprovava "tem" ao lado de "têm", que são palavras diferentes.

**Os alvos das regras udev 82 e 83 passaram a viajar nos pacotes** — e a sair
junto na remoção. E o `TimeoutStopSec` do drop-in do bluetoothd fechou os 42,8
segundos que o gancho de parada podia gastar sem teto.

### A leva da noite de 22/08 — a máscara, a luz, e a auditoria de viés de bancada

Ela pediu a auditoria assim: *"vai ficar pra sempre naquela de 'no meu pc
funciona de boa'."* Quatro varreduras saíram atrás disso, viraram quatro sprints
e trouxeram cura junto.

#### Adicionado

**"A luz não acende" — o botão que a cura da barra nunca teve.** Um por card,
sempre visível e só acionável no rádio (regra dela: botão que some ensina que a
tela é instável). O produto **não** reconecta: ele derruba e espera o PS dela, e
a ausência é a entrega — não existe gesto que traga o controle de volta sem a
mão dela. O botão consulta o sinal antes de oferecer a cura, porque reconectar
com a mesa suja faz a instância nova nascer travada igual.

**O sinal honesto da barra.** Não existe sinal de *"a barra está acesa"*; existe
de *"esta conexão nasceu condenada?"*. Medido com o olho dela, 6 de 6: as quatro
travadas têm `lightbar_escritor_cru_detectado` no journal, as duas sãs não. E
**matar a Steam não cura** — o defeito é gravado no nascimento e só sai na
reconexão. Isso explica por que a cura parecia intermitente.

**A allowlist do Steam Input vira lista, no editor de perfil.** Ela tinha três
jogos marcados e nenhuma tela que os mostrasse: *"a allowlist deveria aparecer
na interface de alguma forma, pra que lá eu possa escolher"*. Cada linha traz o
nome do jogo e o appid; sem nome no disco, a linha mostra o número e diz "nome
não encontrado" em vez de inventar.

**Um perfil por jogo nasce sozinho, sem clique.** Correção dela sobre a própria
escolha: *"por default já deveria ter um perfil por jogo instalado (...) e todas
as próximas vezes esse jogo automaticamente abriria com o perfil aplicado."*
Nunca sobrescreve, e o perfil nasce sem opinião no resto — cor e gatilho de
fábrica seriam o produto escolhendo por ela.

**A ponte privilegiada.** Decisão dela: *"a ideia é que usemos o sudo só na hora
do install e isso vai valer sempre no nosso app. Pode ser um botão."* O install
pede a senha uma vez, instala um helper de verbos mínimos, e o gesto passa a
funcionar sem pedir nada. É o que permite apagar o cache SDP ao mover um
controle entre adaptadores — sem isso o pareamento novo nasce com SDP vazio e o
link cai sozinho, parecendo defeito do controle.

**A central de rádio ganha tela.** O censo do barramento e o apelido dos dongles
nasceram de manhã sem consumidor nenhum e ganharam a seção "A mesa" no mesmo
dia. A coluna "O que é" passa a ser **lida** do kernel — decisão dela,
*"classifica sozinho, você só corrige"* — e os botões só aparecem onde o kernel
não soube. Os três adaptadores idênticos dela ganham nome, endereçado por BD
Address e nunca por `hciN`.

#### Alterado

**A máscara persiste até ELA mudar na interface.** Decisão dela. A premissa
anterior era falsa: a máscara **não** voltava para `xbox` ao fechar a Steam —
quem revertia era a borda de processo, sempre na troca de pid. O eixo foi
partido em dois: liga/desliga continua sendo só dela (opt-out permanente), e a
máscara passa a ser o último gesto, manual ou de perfil. Grava só o que o vpad
vestiu de verdade.

**A allowlist do Steam Input não pula mais o `gamepad_flavor`.** O `mode` carrega
duas coisas: a disputa pelo controle (que a allowlist existe para pular) e o que
o jogo enxerga. Um vpad Xbox **não tem** campo de touchpad, acelerômetro nem
giroscópio no descritor HID — a allowlist estava removendo features em vez de
preservá-las.

**Cada mudança de cor custa um quadro de rádio, e não sete.** `set_rgb` escrevia
dois e `set_players` cinco. Com quatro controles no rádio são 28 quadros onde
bastam 4, e o `dmesg` dela já mostrava `input CRC's check failed`. Os bytes que
saem são os mesmos.

**O mapa de canais separa DÍVIDA de DECISÃO.** A contagem crua dizia 20 linhas
medidas e não acionadas no cabo e 21 no rádio; com a coluna nova, a dívida real
é **1 no cabo e 3 no rádio**, e cada uma tem nome. Um portão que contasse as 41
reprovaria decisão junto com dívida, e seria desligado na primeira semana.

#### Corrigido

**O exame da luz não enxergava controle nenhum no rádio.** O doctor filtrava o
nosso vpad pelo CAMINHO (`*/devices/virtual/*`), e o BlueZ moderno entrega HID
por **uhid**, que é `misc` virtual — então todo DualSense de rádio mora ali. Com
quatro no rádio, o exame dizia *"sem DualSense físico com nó de LED agora"*:
zero de quatro. O filtro passou a ser por identidade, e ficou quatro de quatro.

**O produto escolhia UM adaptador quando há três.** O `head -1` do
`bt_active_mode.sh` prefixava `Nintendo` no adaptador que não hospeda Nintendo
nenhum, e a vigia reafirmava o alvo errado a cada 2 minutos. O doctor passou a
conferir os três e a cobrar só de quem hospeda.

**Uma faixa de MAC não é um fabricante.** Faixas de OUI concretas — a do 8BitDo
dela — eram usadas como identidade de modelo; quem tivesse outro lote receberia
outro comportamento sem aviso. Nasceu `core/linhagem_nintendo.py` para separar
vocabulário de protocolo da bancada desta casa.

**A tela acusava a Steam de escrever a barra, e quem escreve somos nós — 426 a
1.** Medido com `btmont`, 32 s cada: daemon parado = 1 escrita de cor; daemon
rodando = 426 reports. A disputa pelo nó é real; a frase derivada é que mandava
procurar o problema no lugar errado.

**O vigia do Steam Input nascia morto.** Decisão dela: *"o timer nascer
`elapsed` depois de todo `install.sh` é defeito, não política: conserto uma
linha da unidade sem perguntar."* O guarda morto entra como achado do cartão
"Saúde do sistema" — nada de linha permanente dizendo "tudo bem" 99% do tempo.

**A foto da documentação montava a aba diferente do produto.** O
`retratar_abas.py` montava os 19 modos à mão, com uma expansão que não existe no
produto: 1016px na montagem à mão contra 482px no método de produção. **Ela
decidiu a fila de interface olhando essa foto.** Portão novo lê a árvore de
sintaxe do retrato e confere a lista de mixins contra o produto.

**A suíte dependia do terminal de quem a roda.** Nove testes de CLI reprovavam
ou passavam conforme a variável `FORCE_COLOR`: o `rich` decide colorir na
construção do `Console()`, que acontece no import de cada `cmd_*.py`, e o texto
saía com ANSI no meio da saída comparada. A cura mora no topo do `conftest` —
uma fixture, mesmo `autouse`, roda depois da coleta.

**A página de métricas e a ADR-016 param de poder envelhecer caladas.** A ADR
afirmou por um mês que a variável de ambiente tinha "zero ocorrências em
`src/`"; em 01/08 as duas variáveis nasceram. Cada frase verificável das duas
páginas virou asserção derivada do código, nunca copiada do texto.

**O `specs.html` ficava permanentemente sujo no `git status`.** O sanitizador do
pre-commit apara espaço no fim de linha e o gerador os reemitia na execução
seguinte — um arquivo que nunca fica limpo ensina a ignorar o `git status`
inteiro.

**O que a unit chama, o pacote leva.** Cinco scripts em quatro formatos: a
terceira ocorrência da mesma família num único dia, e agora com portão.

## [0.9.4.5] — 2026-08-20

A leva da ponte. O alvo é o QoL de quem não é técnico: abrir o jogo, não andar,
apertar `PS + R3` até andar, e nunca mais precisar fazer isso naquele jogo.

### Adicionado

#### O controle diz em que modo está

Ao trocar de ponte, todos os DualSense conectados piscam três vezes na cor do
modo novo e **voltam à cor do perfil** — um aviso que rouba a cor e não devolve
é defeito, não cura. Steam Input azul claro, Xbox verde claro, Modo Nativo
branco, máscara DualSense rosa, mouse e teclado âmbar.

A piscada é por COR e não por brilho: o brilho da lightbar tem `aciona=não` nos
dois transportes, e isso está medido no mapa de canais. Por rádio usa a rota que
pinta mesmo quando outro processo é dono do nó — o caso "com a Steam aberta".

O ritmo é escolha dela: 0,15s aceso e 0,12s apagado. Ela viu as três opções e
escolheu a mais lenta, com o preço na mesa — quase um segundo de luz piscando
durante a partida. O que ela comprou: dá para contar as três e para **ler a
cor**, que é a única coisa que o aviso tem a dizer.

#### `PS + R3` troca de ponte sem sair do jogo

Escolha dela, e melhor que a proposta original: sendo um clique e não uma
direção, não se confunde com os combos de perfil nem se aperta sem querer.

#### O produto aprende a ponte de cada jogo

O perfil passou a carimbar qual ponte funcionou, quem confirmou e quando. No
lançamento, jogo com carimbo arma direto e a escada não roda; jogo sem carimbo
começa no primeiro degrau. Apertar o gesto é o sinal de que o degrau atual não
serve; parar de apertar, com o jogo vivo, carimba.

A distinção que não se perde: **o gesto é vontade explícita dela e sempre
obedece**; a **escada é o caminho automático** e não roda em jogo que já
funciona.

#### O install garante o que o produto precisa, em qualquer distro

Passou a descobrir a família (apt, dnf, pacman) e a garantir `libhidapi`, o
loader SVG, `gettext` e `libudev` — duas delas não eram citadas uma única vez no
arquivo, e sem a `libhidapi` nenhum aparelho sobe.

#### Um job de CI que executa o instalador de verdade

Em contêiner, como usuária comum. Pagou por si no primeiro uso.

### Corrigido

#### O instalador morria com código 127, calado

`bluetoothctl --version | awk` sem guarda: em máquina sem BlueZ o `command not
found` devolve 127, o `pipefail` propaga e o `set -e` derruba — antes do passo 1
de 11, e o `2>/dev/null` engolia até a mensagem. Era código antigo; nenhuma
máquina de quem desenvolve o pegava.

#### Um soname que o `dlopen` nunca abre

`lib:libhidapi` funcionava enquanto a régua era `grep` na saída do `ldconfig`.
Com `ctypes.CDLL` é `dlopen`, e ele falha em toda máquina.

#### O giroscópio chegava ao jogo com 36% das amostras faltando

Ela disse: *"o giroscópio ficou meio estranho mas deu pra ver que tá sendo
lido"*. Estava certa, e o defeito era de cadência, não de valor — eixo a eixo os
números batiam idênticos entre o controle e o espelho.

Medido no cabo: o nó do físico entrega 251 Hz e o do espelho, 160. O teto de
emissão perguntava *"já passou um período desde a última entrega?"* carimbando o
instante real da chegada; com o teto em 250,0 Hz e o cabo em 250,88, cada report
chegava microssegundos cedo e era sobrescrito pelo seguinte. Bastava a fonte
estar 0,35% acima do teto.

Virou grade de prazo. O teto de 250 não mudou — estava certo; errada era a conta
que o implementava. Conferido na máquina dela depois da cura: **251 Hz no
espelho, perda 0%**, e a telemetria interna saiu de 136,5 para 250,0.

A casa já tinha o aviso: em 15/08 o mapa registrou a fonte em "250,1 Hz" contra
um cap de 250,0. O número estava do lado errado do teto havia quatro dias.

#### O `install.sh` travava para SEMPRE em quem não tem Bluetooth

`btmgmt` fala com o kernel pelo socket de management, e sem adaptador espera uma
resposta que nunca vem: não devolve erro, não devolve vazio, não devolve nada.
Por isso nem o `2>/dev/null` nem o `|| true` que o cercavam serviam. O install
parava no passo 8 de 11, calado. Teto de 5 segundos nos quatro pontos.

Achado porque o job do Arch estava vermelho — e ele não reprovava, **travava**,
morrendo no teto de 30 minutos do CI. Depois da cura: Arch aprovado em 100s,
Debian e Fedora aprovados, os três com o install rodando como usuária comum em
contêiner limpo.

#### No Modo Nativo a aba dizia "Vibração travada" com o motor parado

Medido: `rumble.set` dentro do modo produz **zero write no fio**, e o daemon
respondia `ok`. Pior que a tela mentir — gravar o par DESARMA a cura HARM-16, e
o controle sai do Modo Nativo vibrando, porque quem vibrava ali era o jogo.

Decisão dela, com as três opções na mesa: o daemon **recusa, com motivo**.
Impedir o clique na tela contraria a regra de que a vontade da GUI prevalece;
recusar diz o que aconteceu, impedir esconde. A recusa entra nos três pontos
onde a intenção é gravada — inclusive o "Aplicar" do rodapé, que era o
vazamento silencioso.

E uma frase da aba era falsa por extenso ("Ela continua valendo para a vibração
que você fixar aqui embaixo", dita justamente sob Modo Nativo). Substituída.

#### O doctor não cobrava as duas obrigatórias

E a primeira régua do loader SVG **mentia**: perguntava ao catálogo do
gdk-pixbuf em vez de carregar um SVG. Com o loader mascarado, o catálogo dava
verde numa máquina em que o ícone sairia vazio.

#### A migração do BlueZ ficou de fora do uninstall

Ele achava o adaptador só por `hciconfig` — numa distro que moveu as
depreciadas, o bloco inteiro era pulado em silêncio, inclusive a reversão do
Alias, que sai por D-Bus e nunca precisou dele. O adaptador ficaria chamado
"Nintendo …" para sempre depois de desinstalar.

### O mapa ganhou a direção que faltava

A escada de profundidade media só a ida. Entraram `O JOGO RECEBEU` e `O JOGO
REAGIU`, e o segundo só fecha com o olho dela — não existe régua nesta casa que
leia o estado interno de um jogo sob Proton. Nenhuma célula foi preenchida: esta
onda foi construída com dublê, e preencher sem ensaio é o que o arquivo proíbe.

### Aberto

**Decisão dela pendente:** no «Parar» dentro do Modo Nativo, o daemon hoje SOLTA
o par (volta ao passthrough, mantendo a HARM-16 armada). A alternativa é recusar
o gesto igual aos outros dois. A medição de 19/08 levantou a pergunta e não a
respondeu.

Parte desta onda JÁ foi vista em hardware, na bancada de 19→20/08 com ela ao
controle: o `PS + R3` trocou a ponte dentro do Jogo Fictício A na primeira tentativa
(`gestos=1`, de `dualsense` para `xbox`) e o jogo passou a andar; o carimbo por
silêncio gravou a ponte do Ficticio13 sozinho; o daemon recusou vibração em Modo
Nativo com a frase certa; e o giroscópio foi medido antes e depois da cura. O
que segue sem prova de plástico: as cinco cores da piscada, e o carimbo depois
de um gesto (o Jogo Fictício A fechou aos 95 s, e a regra pede 180). O roteiro de validação está em
[`docs/process/sprints/arquivados/2026-08-19-PROVA-NO-PLASTICO-01-o-roteiro-de-quarenta-minutos-com-o-controle-na-mao.md`](docs/process/sprints/arquivados/2026-08-19-PROVA-NO-PLASTICO-01-o-roteiro-de-quarenta-minutos-com-o-controle-na-mao.md).

### A leva de 20/08 — o censo das nove abas, e a régua que faltava

Esta parte entrou **depois** da primeira publicação da 0.9.4.5 e faz parte dela:
o release foi regerado em 21/08/2026 para conter tudo o que a bancada de
19→20/08 fechou, com o mesmo número.

#### O «Parar» da vibração era o terceiro botão, e o único que continuou mentindo

A leva de 19/08 curou o "Aplicar" e o "Testar" e parou ali. Dentro do Modo
Nativo o «Parar» seguia anunciando "Vibração parada (travada em silêncio)" — e
ali o daemon não trava silêncio nenhum: ele **solta** o par que o Hefesto
segurava, e o motor que estiver girando é o do jogo, pelo hidraw, fora do
alcance do produto.

A régua escrita na véspera não pegava este caso, por desenho: ela olhava só
`status == "recusado"`, e esta resposta vem com `status: "ok"` — parte do pedido
foi realizada. A regra passou a ser mais simples e mais verdadeira: **se o
daemon mandou uma frase, ela é para ela.**

#### Na mesa cheia, o controle deslizante mexia no microfone de outra pessoa

O card de cada controle manda o `uniq` junto do `mic.volume.set`, e o handler o
descartava — por escrito, numa docstring que declarava a premissa: "há uma fonte
de captura por máquina". **A premissa já estava derrubada pela própria casa:**
com dois DualSense no cabo há duas placas de som, cada uma pendurada no seu
dispositivo USB, e foi por isso que `usb_pai_por_uniq` nasceu em 15/08.

Na prática: ela mexia no deslizante do card do Jogador 2 e abaixava o microfone
do Jogador 1. A cura reusa a peça que já existia — `usb_pai` desceu para
`integrations/`, a camada neutra, com reexport para quem já importava de `app/`.
Duplicar criaria duas verdades sobre o mesmo sysfs.

#### O portão aceitava prova de IDA como prova de VOLTA

O buraco irmão do de 12/08. O casamento ensaio-célula era `(linha_id,
transporte)` e nada mais, então uma linha que **tem** ensaios podia ser promovida
a qualquer degrau — inclusive aos dois de ENTRADA — sustentada por medições de
outra coisa inteira.

Reproduzido à mão, em cópia descartável, antes de acreditar em qualquer agente:
`ate_onde_foi = O JOGO REAGIU` nos dois lados de `luz.lightbar.cor@dualsense`,
cujos ensaios falam todos de acender lightbar, e o portão devolveu exit 0.

A cura é o ensaio **dizer** o que mediu: a coluna `degrau` nasce vazia nos 177
ensaios, e vazio quer dizer "não declarou" — nunca "serve para tudo". A regra
vale só para os degraus de ENTRADA; os de saída continuam sustentados pelo
caderno, porque reprovar afirmação verdadeira é o erro que esta casa já pagou
duas vezes.

#### O eixo de ponte entra pelo caderno, onde mora a prova

`ensaios.csv` ganhou `ponte`, ao lado do `degrau`. As 177 linhas ficam vazias e
nenhuma célula antiga foi alterada. O casamento passa a ser `(linha_id,
transporte, ponte)`, com compatibilidade explícita: ensaio de ponte vazia
sustenta qualquer ponte, ensaio com ponte só sustenta a dela.

O mapa ganhou duas colunas globais — 45 para 47 — e as 308 linhas continuam 308.
Dez células nascem preenchidas, e **nenhuma é medição**: são as dez chaves que o
`ponte_escada.py` já nomeia por escrito, conferidas verbatim contra a fonte e
confirmadas por régua independente. O portão 15, `ponte-nao-declarada`, nasce
verde.

#### A suíte criava 1289 teclados de verdade no kernel dela, por dia

Ela relatou janelas saindo de tela cheia sozinhas e suspeitou de tecla presa. O
kernel contava outra história: 1289 nós `Virtual Keyboard` criados naquele dia,
51 nos últimos trinta minutos, cada um vivendo cerca de 0,4 ms. **Eram meus** —
cada `pytest -q` cria centenas deles, e a suíte rodou quinze vezes naquela
sessão, por cima da sessão dela.

Para o compositor Wayland cada add/remove de teclado é um re-assentamento de
seat, e superfície em tela cheia larga o fullscreen numa troca de foco. Nenhum
Esc precisava existir — e foi atrás do Esc que fui primeiro, ancorada em duas
linhas de log que depois se provaram falsas.

A raiz não é a suíte ser desleixada: é a máquina de desenvolvimento ser a mesma
em que ela joga, trabalha e assiste. Prova, com a suíte inteira: teclados neste
boot antes 1340, depois 1340. Criados por esta rodada: zero. Custo em produção:
nenhum — isto vive só na suíte.

#### A régua da direção de ENTRADA existe — e diz que não fecha nada hoje

A VOLTA (O JOGO RECEBEU e O JOGO REAGIU) tinha zero células desde que os degraus
nasceram em 19/08, porque não existia instrumento. Agora existem dois, e são
independentes de propósito: portão em série engana, e duas réguas é o que revela
quando uma olha para o lugar errado.

O produto passou a declarar qual nó ele é (`evdev`, `hidraw`, `inode`,
`game_open`) — o `game_open` existia, era agregado, e nunca saía por IPC.

E o resultado honesto: **zero células preenchidas, e não por preguiça.** Três
travas medidas — a régua do log é cega ao transporte; só há um log de Proton na
máquina, e é sessão de cabo; e as duas réguas são de nó, não de tecla. Das 26
células candidatas, 22 são de tecla e precisam da régua que abre o nó, que não
foi construída porque abrir o nó arma o modo jogo e deixa o controle vibrando.
Isso exige a máquina viva e um jogo aberto.

O contrato foi cumprido e conferido por hash: mapa e caderno idênticos a HEAD.

## [0.9.4.4] — 2026-08-19

A leva dos três portões. Ela não conseguia jogar o FICTICIO04, e a noite foi
gasta procurando **um** defeito onde havia **três** — em série, cada um bastando
sozinho para o jogo continuar injogável. Consertar um deixava o sintoma
IDÊNTICO, e um conserto certo que não muda o sintoma parece um conserto errado.

A lição, e ela é geral: com portões em série, *"o jogo funcionou?"* não é
instrumento — ele não sabe atribuir. Cada portão precisa da sua própria régua.

### Corrigido

#### O produto trocava o Proton que ela tinha escolhido

Em 14/08 o "Travar Proton validado" substituiu, sem perguntar e sem avisar, a
ferramenta de compatibilidade de **três** jogos que já tinham escolha
deliberada — entre eles o FICTICIO04, que saiu de `proton_11` para
`GE-Proton10-34`. Dos 19 jogos da leva, 16 não tinham nada e nada perderam.

Entrada **de jogo** que já aponta para outra ferramenta passa a ser
`preservado`: o arquivo não muda naquela linha. A entrada global `"0"` fica de
fora de propósito — travar o padrão do Steam Play é a função declarada do
recurso, e ela tem volta no uninstall. E a contagem parou de mentir: `locked`
conta o que travou, `skipped` conta o que respeitou.

*Provado no ciclo real:* `uninstall` seguido de `install` completo devolveu
`added: 16, preservado: 3`, com os três de sempre intactos.

#### O retorno fundia três desfechos num `True`, e o laço matava o controle

`set_gamepad_emulation` devolvia `True` para aplicou, já-estava e **bloqueado**.
Quem chamava acreditava ter convergido e pedia de novo; a divergência persistia;
o gamepad virtual era destruído e recriado em laço, e cada recriação invalida o
handle que o jogo abriu. O journal registrava `mode=aplicado` sete
milissegundos depois de `vpad_recriacao_bloqueada_por_jogo`.

Os desfechos ganharam nome (`aplicado`, `ja_estava`, `adiado_jogo_aberto`,
`bloqueado_por_jogo`), o bloqueio virou estado estável que ESPERA em vez de
repetir, e o journal avisa uma vez por episódio.

#### A cor que o GTK aplicava e não pintava

As cinco classes de cor do tema nasceram soltas e perdiam a disputa de
especificidade para a regra que casa o label diretamente — a classe era
aplicada e o texto saía branco. Doze lugares sofriam, dois deles rótulos do
próprio `main.glade`. A casa já tinha visto o sintoma e contornado sem achar a
causa. Nenhuma cor mudou; mudou quem ganha.

#### O botão do microfone pipocava

Três alternâncias em 2,5 segundos no journal — não é mão humana, e o mudo é
travado no sistema inteiro. Entrou uma janela de sossego de 1 s contada do fim
do toggle anterior: N bordas viram um toggle.

### Adicionado

#### A lista de exceções passou a LIGAR o Steam Input

Ela só preservava o que já estava ligado — o próprio produto nomeava isso, no
estorvo `excecao_inerte`, e nunca agia. Jogos que só aceitam Steam Input, como
o FICTICIO04, ficavam sem a única ponte que os fazia funcionar, e o guarda a
desligava de volta.

#### `PS + seta direita` — próxima ponte

Gesto no controle, sem sair do jogo. Antes disso o despacho de combos era uma
cadeia de ifs, e um combo novo cairia no "perfil anterior" no meio da partida.

#### A aba Início diz qual ponte está de pé

Duas linhas novas: por onde o jogo recebe o controle agora, e — só quando há
divergência — o que ela pediu, com o motivo e o caminho.

### Aberto, e dito

O gesto ainda executa a recriação que a medição de 23/07 apontou como fatal
para a partida; a sobreposição de dois gamepads virtuais é necessária e **não**
suficiente, porque metade de cada ponte é variável de ambiente congelada no
lançamento; e a cadeia causal entre o Proton trocado e o microfone continua sem
prova. Tudo em
[`docs/process/sprints/arquivados/2026-08-19-TRES-PORTOES-01-nao-anda-nem-o-microfone.md`](docs/process/sprints/arquivados/2026-08-19-TRES-PORTOES-01-nao-anda-nem-o-microfone.md).

## [0.9.4.3] — 2026-08-18

A leva da portabilidade. Quatro defeitos com a mesma assinatura: código que só
tinha sido exercitado na máquina onde nasceu. A bancada de medição desta leva é
outra — Pop!_OS 22.04, GNOME, Python 3.10, systemd 249 —, e foi ela que os
revelou.

### Corrigido

#### O `install.sh` morria com código 2 e sem dizer uma palavra

`ls` num diretório inexistente devolve 2, o `pipefail` propaga o código pelo
`| head -1` e o `set -euo pipefail` derruba o script inteiro. Acontecia no passo
do backport do BlueZ, e o comentário logo abaixo da linha já dizia a intenção
certa — *"(d) .debs ausentes: NÃO falha o install, só orienta o build"*. Falhava
mesmo assim, em toda máquina que nunca compilou o backport, e sem mensagem: o
usuário via a instalação parar no meio sem motivo aparente.

#### O Proton não extraía sob Python 3.10

O `data_filter` do 3.10 erra o cálculo de symlink relativo e recusa links
internos legítimos do GE-Proton — `files/share/default_pfx/.../start.exe` aponta
cinco níveis acima e cai dentro de `files/lib/wine/`, mas o filtro o lê como
saída do destino. O 3.11+ acerta. Como o tarball já passou pelo SHA256 fixado
antes de chegar à extração, no 3.10 o filtro cai para `tar`, que segue barrando
caminho absoluto e path traversal.

#### O `hefesto-bt-agent` num loop de core-dump

`sched_setattr` (syscall 314) mora em `@resources`, negado na unit, e o
`bt-agent` do bluez-tools a chama no start. Sob systemd 249 o seccomp matava o
processo com SIGSYS, seis vezes seguidas, até o systemd desistir. Re-permitida
sozinha, com o resto de `@resources` negado.

#### A janela nascia maior do que a tela comporta

Com um controle CONECTADO o card entra, o conteúdo passa a pedir mais que os
830px do `default-height`, e a janela nascia com 955px contra 952 de área útil.
O rodapé — Aplicar/Salvar Perfil/Importar/Restaurar — saía por baixo da borda, e
a decoração daquela sessão não oferecia maximizar: não havia gesto nenhum para
corrigir de dentro.

Cortar por fora não bastava: o GTK não deixa a janela encolher abaixo do MÍNIMO
do conteúdo, e o piso era 913 (header 127 + notebook 734 + rodapé 52). Dentro do
notebook, nove abas pediam 46px ou menos — quem sustentava os 734 era a aba
Sistema, com 686, a única fora do `_wrap_notebook_pages_in_scroll` e de
propósito. A folga passou a sair do `min_content_height` do log, que cede só o
que falta, nunca abaixo de 60px, e apenas quando falta.

#### O ícone da bandeja sumia da barra, sem um erro no log

A bandeja subia, o item aparecia registrado no `StatusNotifierWatcher`, o
arquivo estava no disco e o cache do tema tinha sido atualizado. Duas causas
empilhadas: o snap do terminal exporta `GDK_PIXBUF_MODULE_FILE` apontando para
um cache de loaders sem svg — e todo processo GTK lançado dali perde o loader
de SVG do sistema, não só a bandeja; e o painel, que é quem resolve o nome do
ícone, carregou o tema no login, antes de o Hefesto existir no disco.

#### O ícone da bandeja saía como três pontinhos fora do COSMIC

O símbolo monocromático foi desenhado e medido no painel do COSMIC, que o
recolore com a cor do tema. No painel do GNOME ele não é desenhado: sai o
marcador de ícone faltando, pedido pelo NOME ou pelo CAMINHO ABSOLUTO — as duas
formas medidas, e o mesmo painel desenhando o PNG colorido sem titubear. Fora do
COSMIC a preferência agora se inverte. Não era um ícone mais feio: era a
ausência dele.

#### O card voltou a dançar entre a frase curta e a longa

`do_get_preferred_height` pedia a reserva de altura sem largura, e o GTK passa
por ali antes da primeira alocação, quando `get_allocated_width()` ainda vale 1
— a reserva devolvia zero. O teste e a cura anterior entraram juntos e nunca
tinham passado por CI: estreou quebrado.

#### O `lint-test` morria antes de rodar lint ou teste

O job não reprovava por ruff nem por asserção: parava no Censo de coleta, com
`erros_de_coleta=1`, e `ruff`/`pytest` nunca chegavam a executar. Um módulo
importava `gi` sem a guarda `exigir_gi_real` e derrubava a coleta inteira no
runner headless.

### Alterado

#### O backport do BlueZ saiu pelo tarball, e o portão passa a medir o rádio

A receita da ONDA-R dava o backport como inexecutável fora do Ubuntu 24.04, e
tinha razão pela metade: o `.deb` do resolute exige glib 2.80, libell 0.64,
json-c 0.17 e debhelper 13.14, e o jammy traz 2.72 / 0.49 / 0.15 / 13.6. Só que
essas versões são exigência do EMPACOTAMENTO — o `configure.ac` do 5.86 pede
`dbus>=1.10`, `libudev>=196`, `json-c>=0.13` e `ell>=0.39`, e os quatro já
estavam satisfeitos. O 5.86 compilou do tarball upstream e a unit passou a
apontar para ele por drop-in; o journal responde `Bluetooth daemon 5.86` e o
binário do sistema fica intacto.

Com isso o doctor virou mentiroso ao contrário: lia `dpkg-query -W bluez`, via
5.64 e reprovava a cura que já estava de pé. Ele e o `install.sh` passaram a ler
o `ExecStart` da unit e perguntar a versão ao binário que o systemd realmente
executa; o dpkg vira fallback para quando o daemon está parado.

#### O README encolheu de 487 para 266 linhas

Saíram as notas datadas, os graus de prova e as referências a sprints — isso é
diário de processo, não capa. Ficaram as dez capturas, as badges e as
limitações, ditas de forma direta. A badge de CI voltou a renderizar: o
sanitizador global passou a preservar o dono em `github.com/<user>/`, e as
quatro URLs redigidas — badge que não carregava e `git clone` que ninguém
conseguia copiar — voltaram a funcionar.


### Corrigido

#### MESA-CHEIA-12 — o controle acendia um número e era chamado de outro

Medido em **15/08/2026, 01h00**, com os quatro DualSense dela no rádio: o
`daemon.state_full` publicava jogador 1/2/3/4 e as barras de LED acendiam
1/4/2/3. Três dos quatro controles diziam uma coisa na tela e outra no
plástico, e um `coop.sync` não corrigia — o daemon reescrevia o desenho certo
ativamente; quem estava errado era o número publicado.

Eram **dois espaços de numeração** disputando a mesma palavra "jogador":

- a **barra de LED** (e a cor automática) sempre saíram da FILA DE CHEGADA —
  `identity_registry.slot_for`, a ordem de primeira aparição gravada em
  `controllers.json`, contada entre quem está presente;
- o **número publicado** saía de `CoopManager.player_indexes()` →
  `_SecondaryPlayer.player_index`, o índice de alocação do vpad do co-op, que
  é a ordem em que o `EVIOCGRAB` de cada secundário confirmou na sessão.

As duas ordens só coincidem por sorte, e um replug basta para separá-las.

A verdade única é a ordem de chegada — decisão dela na sprint da cor e do som
(*"a ordem deve ser por ordem de conexão daquele momento"*). `player_indexes()`
passou a sair de `CoopManager.numeros_de_jogador()`, a MESMA função que escolhe
o desenho da barra: a lâmpada e o rótulo não podem mais discordar, por
construção. Sem registro de identidade (FakeController, backend legado) cada um
cai no `fallback` histórico — nada muda para quem não tem fila.

Fica de fora, declarado: o **nome do vpad** (`Hefesto P{n}`) é congelado quando
o jogador nasce, e a colocação na fila é dinâmica — casar os dois exigiria
recriar o vpad no meio da sessão, que o jogo enxerga como gamepad
desconectando. É o que mantém `TestPrimarioQueNaoEOPrimeiroDaFila` vermelho e
declarado em `test_lugar_a_mesa_numero_de_jogador_nao_se_repete.py`, cujo grau
subiu de "suspeita com mecanismo" para **MEDIDO**.

#### O portão do `sudo` reprovava o registro do próprio conserto

A suíte estava **vermelha desde 13/08** (9334 verdes, 1 falha) e a falha era um
falso positivo: o índice das doze levas, na linha da leva 9, registra que o
README do DKMS **parou de ensinar** a invocação com `sudo` — e cita a forma
removida para poder dizer que a removeu. O portão casa a forma proibida e é cego
a contexto: não distingue **ensinar** de **contar que parou de ensinar**.

(Esta seção não reproduz o comando de propósito. Escrevê-lo aqui reprova o
portão — como reprovou na primeira versão deste texto, que o citava literal.
O CHANGELOG não precisa da forma exata; os documentos dispensados já a
guardam.)

A docstring do próprio teste já declarava a regra (*"o que o portão proíbe é a
instrução, não a menção"*) e a casa já tinha o mecanismo: `DISPENSAS`, com razão
escrita por linha, usada três vezes para o mesmo caso. A quarta entrou no mesmo
formato.

E a dispensa deixou de ser barata. Ela vale por **arquivo inteiro**, então
dispensar preventivamente desligaria o portão para tudo que fosse escrito
naquele arquivo depois — a forma clássica de um portão verde deixar de valer.
O teste novo exige de cada linha que o arquivo exista, seja rastreado e
**contenha de fato** a forma proibida hoje; dispensa que sobrevive ao texto que
a justificava reprova como rançosa.

#### QUATRO-COMPONENTES-02 — o portão exigia do Cargo uma versão que o Cargo recusa

O applet COSMIC parou de compilar quando a canônica passou a ter quatro
componentes (13/08, série `0.9.4.x`). O `check_version_consistency.py` compara
por **igualdade de string**, então a menor edição que o deixava verde era
escrever `0.9.4.2` no `Cargo.toml` — e o Cargo não aceita quatro componentes:

```
error: unexpected character '.' after patch version number
```

O estrago era **silencioso**: o passo do `install.sh` avisa
`build/instalacao do applet falhou` e segue. Quem instalasse ficava sem applet
sem que nada reprovasse. É a régua desenhando o conserto errado — a mesma
família do PORTAO-VIVO-01, com outra roupa.

A quarta casa passa a entrar como **build metadata** (`0.9.4+2`), traduzida por
`versao_para_cargo()` no portão. `+W` e não `-W`: metadata não conta na
precedência SemVer, então `0.9.4+2` ordena **igual** a `0.9.4` — que é o que a
série `0.9.4.x` significa. `0.9.4-2` também compilaria e estaria errado: é
pre-release, ordenaria **antes** da `0.9.4` e inverteria a história.

O `Cargo.lock` virou alvo do mesmo portão. Ele estava em **`9.3.2`** — nem a
canônica, nem versão que este projeto já teve. O comentário do `Cargo.toml`
*pedia* para subir os dois juntos, e pedir não é portão: só o `cargo build`
corrigia, sujando a árvore no meio do release.

Sete testes novos, e a mordida conferida arrancando a cura: com `0.9.4.2` de
volta no `Cargo.toml`, quatro testes reprovam e o portão sai com `rc=1`. Um
deles chama o **`cargo verify-project` de verdade** — quem julga o manifesto é o
Cargo, não o nosso regex, que foi exatamente o buraco por onde isto passou.

## [0.9.4.2] — 2026-08-13

### A bancada de 12/08 à noite: quatro controles na mesa, e o que passou a estar PROVADO

Quatro DualSense — **dois no cabo e dois no rádio** —, com o olho dela em cada
leitura. É a bancada que converte as curas da véspera de *"montou"* para **o
aparelho obedeceu**, que é a única afirmação que esta casa aceita como forte.

| o que foi medido | o que o aparelho respondeu |
|---|---|
| Vibração que o jogo manda, **serviço vivo**, cabo e rádio | **contínua**: 8,26 s num controle do cabo e 8,28 s no cabo e no rádio disparados juntos, numa janela de 8 s. **Primeira vez** que o rádio dura a janela inteira — em 11/08 dava um tranco e morria |
| Os **quatro** vibrando sob carga, duas rodadas | **duração igual** nas duas. Em 11/08, com o keepalive perpétuo, saía *"por duração diferente"* |
| Gatilho `Rigid` só no L2, nos quatro | **L2 duro nos quatro**, cabo e rádio, com o R2 solto como controle negativo |
| Gatilho só no R2 de **um** controle do rádio, mirado por MAC | **só o mirado endureceu** — o endereçamento por MAC é respeitado no Bluetooth |
| Cor mirada por MAC num controle do cabo | **só ele ficou verde**; os outros três com a cor de antes |
| Cor por report cru, **sem serviço e sem Steam** | pintou os dois do rádio **e durou 136 s** sem reforço nenhum |
| Cor pelo caminho do sistema, mesmas condições | **também obedece** — a rota não é morta; o que a derruba é a disputa na conexão |
| Numeração de jogador quando um controle cai | **renumera** os que ficam (P4 → P3) e **devolve** o número quando ele volta |

**A hipótese grande da véspera não se confirmou, e isso vale mais que uma cura.**
Estava escrito que a rota `hidraw` suprimida por Bluetooth seria a causa-raiz
compartilhada de rumble, gatilho e luz. **É falso:** a supressão limpa **só** os
bits de LED — rumble e gatilho **sempre** saíram por `hidraw` no rádio, e a
bancada provou isso ao vê-los funcionar lá. A hipótese vale para a **lightbar** e
o **número de jogador**, e só.

O caderno de ensaios saiu de 57 para **77** linhas, e o mapa de canais passou a
ter **15** células no grau mais forte — nenhuma delas sem ensaio que a sustente.

### Os instrumentos de medir estavam mentindo — cinco curas, e nenhuma no produto

Não se conserta um produto com uma régua torta. Estas cinco não mudam uma linha
do que roda na máquina dela; mudam o que a casa é capaz de **saber**.

**A guarda da árvore congelada confundia bytecode com produto.** A
`ARVORE-CONGELADA-01` fotografa a árvore no início da sessão e acusa mudança no
fim. Medido em 12/08: cinco testes verdes e o `pytest` **saindo com código 1**,
acusando o `APAGADO` de um `.pyc` que o próprio teste tinha acabado de criar
dentro da cópia congelada — ele importa um script de lá por `importlib`, e o
CPython escreve o bytecode ao lado do fonte. O job `lint-test` do CI estava
nesse estado **desde 11/08**, e *"a suíte passou"* tinha deixado de ser
verificável nesta casa. A cura é a **simetria**: o filtro que a foto usa passa a
valer também na comparação. Nada de desligar a guarda — e há um caso que passa
nos dois estados, de propósito, para impedir que a cura vire isso.

**A bancada não abria desde a migração v2.** `bancada.py` estourava `KeyError`
em `grau` e `ressalva` — colunas que a versão 2 do mapa renomeou por transporte
(`cabo_grau`/`radio_grau`). O painel de bancada existia e ninguém conseguia
olhar por ele.

**O `--check` do mapa de canais dava verde falso.** Ele comparava **mtime**, e
mtime num runner é ordem de checkout, não histórico de edição: o `specs.html`
(raiz) nasce sempre *"mais novo"* que `docs/` e `scripts/`, então o passo passava
**sempre**, qualquer que fosse o conteúdo. Agora regenera a página em memória e
compara o **conteúdo** — morde igual no runner e na máquina de quem edita.

**Grau forte sem ensaio passa a reprovar.** Medido por mutação numa cópia da
árvore: um agente escreveu a afirmação mais forte do vocabulário da casa
(`O APARELHO OBEDECEU`, `provado_por = olho-dela`, data de hoje) numa linha com
**zero** ensaios no caderno, e o portão devolveu exatamente o mesmo número de
reprovações de antes. A mentira passava inteira, porque o portão não mencionava o
caderno uma única vez. Agora exige ensaio — e o caso simétrico (grau forte **com**
ensaio passa) impede a regra de virar *"grau é proibido"*.

**Os ensaios recusam o vpad do próprio produto — `VPAD-NO-ESPELHO-01`.** A
pergunta *"este nó é um gamepad virtual do Hefesto?"* estava escrita **três
vezes**, uma por instrumento, e respondia coisas diferentes: um aceitava mirar
nos quatro vpads do co-op rotulados como `cabo` — defeito medido na mesa —, e os
outros dois acertavam **por acidente**, imunes só porque filtram PID. Como o
DualSense Edge **existe de verdade**, acrescentar o PID dele à lista é uma coisa
razoável de se querer fazer, e no dia em que alguém fizesse os três estariam
medindo o espelho. Agora a régua é uma só, em `scripts/identidade_do_vpad.py`.

### Portões: quem guarda os guardas

**Os portões que o `GUIA.md` manda rodar continuam ligados no CI**, e agora
isso é verificado. Medido em 12/08: um único teste da suíte inteira abria o
`ci.yml`, e ele só olhava os dois comandos do mapa. O job `packaging-parity`
podia ser apagado — ou ganhar `continue-on-error` — e **nada** reprovaria; ele é
justamente o portão que cobra *"a cura chegou ao instalador"*. O guarda do
instalador não tinha guarda. A lista é **derivada** do próprio `GUIA.md`, nunca
digitada: portão novo entra sozinho, no mesmo commit.

**Artefato de sistema sem dono passa a reprovar no portão de paridade.** Das
dezessete seções daquele portão, só duas eram genéricas; as treze unidades
`systemd` de `assets/` não tinham laço nenhum. Uma unit nova entrava na árvore e
instalador nenhum era cobrado por ela.

**As funções `*_host` do instalador alcançam os dois lados do `exit 0`** — o
buraco em que uma cura escrita depois da saída antecipada nunca chegava a rodar.

**`A-CASA-SABE-E-O-PRODUTO-NAO-FAZ-01`: promessa sem caminho.** É o defeito mais
caro desta casa — a cura escrita e nunca ligada — e agora tem portão próprio, em
`tests/unit/portao_a_casa_sabe_e_o_produto_nao_faz.py`. Ele mora **fora** da
varredura padrão do `pytest` (sem o prefixo `test_`) por causa do custo, e roda
no job `promessa-sem-caminho` do CI.

### Produto: a rota do rádio em regime, o LED do mudo e as métricas ao desligar

**`ROTA-BT-EM-REGIME-01` — por rádio, cor e número de jogador saem TAMBÉM pelo
report `0x31`.** Até aqui o rádio tinha **uma** rota só, a do sistema, e é
justamente a que perde a disputa com a Steam na conexão. A bancada mediu as duas
rotas sem escritor concorrente e as **duas** obedecem; com a Steam viva, só a
crua pinta. São **duas** luzes, e a Steam repinta as duas — por isso a cor e o
número saem no mesmo report.

**`AUDIO-OWNER-01`, o terceiro campo: o LED do mudo que o produto apagava.** O
`common[8]` é o LED do botão de microfone, e o kernel o escreve **uma vez**, na
borda do botão, junto com o mudo de verdade no firmware. Nós autorizávamos o
mesmo byte em **todo** report, escrevendo um valor que ninguém tinha definido: ela
apertava o mudo, o kernel acendia a luz e mutava o microfone, e o report seguinte
**apagava a luz sem desmutar**. O microfone seguia mudo com a luz apagada — o
produto mentia sobre o estado do microfone dela. A cura é posse por byte: sem
dono, o bit sai apagado e o byte fica inerte. Este registrador não tem caminho de
leitura, então **não escrever é o único write não-destrutivo**.

**As métricas passam a ser encerradas no desligamento** — o `_stop_metrics`
existia e não era chamado no caminho de shutdown.

### O daemon varria a tabela de processos inteira, duas vezes por segundo

Caçando stuttering em jogos, o `strace -c -f` no daemon vivo devolveu um número
que não tinha explicação inocente: **1.287 `openat` por segundo**, com a máquina
parada. O rastro com nomes contou o resto — a cada **2,003 s cravados** o daemon
forkava `pgrep -af "SteamLaunch AppId="`, e o `pgrep` lê **cinco** arquivos por
processo (`status`, `stat`, `cmdline`, `cgroup`, `ctty`) mais um `/proc/uptime`,
vezes ~425 pids. Em 10 s: 2.046 `cmdline`, 2.046 `status`, 2.051 `uptime`.

De brinde, 10 `execve` desperdiçados a cada 5 s: o `PATH` erra cinco vezes
(`~/.cargo/bin`, `~/.local/bin`, `/usr/local/sbin`, `/usr/local/bin`,
`/usr/sbin`) antes de achar o `pgrep` em `/usr/bin`.

Quem paga essa conta é `steam_game_running_appid()`, chamada pelo poll loop em
`lifecycle._sync_game_signal`. E o mecanismo pelo qual isso morde um jogo é ler
`/proc/<pid>/cmdline` de **todo** processo: cada leitura toma o `mmap_read_lock`
do alvo, inclusive o do jogo.

**A honestidade sobre a evidência:** o teste de causalidade (SIGSTOP no daemon,
12 s, SIGCONT) **não** condenou o daemon — 32.320 → 32.401 → 31.822 ctxt/s no
sistema, tudo dentro do ruído. Mas rodou **sem jogo aberto**, então também não o
absolve. O que segue é redução de custo com semântica idêntica, não a cura de um
bug provado.

A varredura foi para uma helper nova, `_steam_launch_cmdline()`, com duas
camadas. A primeira é o **marker que o próprio wrapper já grava**: o
`hefesto-launch` escreve `appid` e `pid` em `launch_env/last_run` exatamente para
isto. Confirmamos lendo a cmdline desse pid — se casa a agulha E o appid, acabou
em 2 `open`. É a confirmação que elimina o "pid reuse" do NUMA-01: não
confiamos no pid sozinho, então nem precisamos do `last_exit` aqui. A segunda é
a varredura de `/proc` em Python puro, para quando o marker falta (jogo lançado
fora do wrapper, atalho não-Steam, marker de um launch morto): **um** arquivo por
pid em vez de cinco, e sem `fork`/`execve`.

Medido, mesma máquina: **10,76 ms → 1,85 ms por chamada** (5,8×), `execve` de 6
para 0. Caso comum com jogo aberto pelo wrapper: de ~1.287 para **2** `openat`
por tique.

`steam_game_running()` e `steam_game_running_appid()` mantêm assinatura e
semântica; os 266 testes que as cobrem passam sem alteração.

#### O que a auditoria adversarial encontrou depois — e que virou parte da cura

Uma segunda leitura, adversarial, achou um defeito **grave** na primeira versão
desta mudança. Ele fica registrado porque a lição é reaproveitável.

A varredura devolve **uma** cmdline: a primeira em ordem de pid. E existem, vivos
nesta máquina, processos cuja cmdline **contém a agulha porque estão procurando
por ela** — `pgrep -f 'reaper SteamLaunch AppId='` do `aurora-game-watch-daemon.sh`
(a cada 15 s) e do nosso próprio `scripts/disable_steam_input.sh` (a cada 30 min).
O `pgrep` exclui o próprio pid, nunca o do vizinho.

Com a agulha como substring solta, uma dessas iscas com pid **menor** que o do
jogo fazia `steam_game_running()` dizer `True` e `steam_game_running_appid()`
dizer `None`, ao mesmo tempo. Duas consequências reais:

- `app/actions/base.py` — o botão "Fechar o jogo e abrir de novo" pega o appid
  ANTES de fechar e só reabre `if appid is not None`. Com `None`: **fechava e não
  reabria** — exatamente o defeito que a RELANCAR-AGORA-01 existe para curar.
- `daemon/lifecycle.py` (tique de 2 s) — `set_steam_jogo_appid(None)` sumia com a
  aba "No jogo" no meio da partida.

Correção: a agulha virou `re.compile(r"SteamLaunch AppId=\d")`. Exigir um dígito
derruba as iscas (elas terminam no `=`) e torna `running()`/`appid()` consistentes
por construção — se casou, há appid para extrair. O `disable_steam_input.sh`
ganhou o idioma `'SteamLaunch[ ]AppId=[0-9]'` para deixar de ser isca ele mesmo.

Ainda da auditoria, três acertos menores: a confirmação do marker ganhou `\b`
(um marker de appid `159` confirmava por prefixo contra um jogo `1599660`); o
`except Exception` do import tardio virou `except (ImportError, OSError)`, para
que um rename futuro em `read_last_run_*` não degrade em silêncio para a
varredura completa; e o comentário que alegava import circular foi corrigido —
`daemon/launch_env` não importa nada deste módulo, a razão do import tardio é
que este arquivo é stdlib puro para o `uninstall.sh` poder rodá-lo sem `.venv`.

Os números do docstring também foram corrigidos: os ~3 `openat` por tique valem
**enquanto o jogo lançado pelo wrapper está vivo**. Com o jogo fechado — que é o
estado permanente de um daemon 24/7 — o marker aponta para um pid morto e caímos
na varredura: **400 `openat`, 4,2 ms**. Contra os ~2.100 do `pgrep`, ainda ~5x
menos e sem `fork`/`execve`, mas não é a mesma frase.

E o buraco de cobertura foi fechado: `tests/unit/test_steam_launch_scan.py`, 11
testes com `/proc` sintético (isca sozinha, isca antes e depois do jogo em ambas
as ordens, ExecCondition das units, cmdline vazia, `listdir` falhando, marker
válido/morto/de-outro-appid, import sem venv). A auditoria mostrou que a suíte
antiga **passaria idêntica se a função devolvesse sempre `None`** — verde não era
evidência. Estes falham: com a regex antiga restaurada, 3 deles quebram.

## [0.9.4] — 2026-08-12

### Uma noite de bancada com quatro controles, e três defeitos com a mesma forma

Ela pôs quatro DualSense na mesa — dois no cabo, dois no rádio — e mediu com o
olho dela em cada passo. O caderno de eliminação saiu de 14 para 58 ensaios, e
cinco linhas do mapa de canais chegaram ao grau que significa **o aparelho
obedeceu, e alguém viu**.

Os três defeitos que fecharam têm a mesma raiz: **o produto decidia durante uma
sequência de eventos, em vez de esperar ela sossegar.**

**A vibração que um jogo manda parava quase na hora.** O keepalive do daemon
escrevia com os bytes de motor em zero meio segundo depois, e o motor morria.
Isolado por dose-resposta: com a constante em 8 s, a vibração passou a durar oito
segundos exatos. Agora o keepalive se limita a uma janela de confirmação após
cada mudança real — reconfirmar cobre report perdido, reconfirmar para sempre só
apaga vibração alheia.

**A barra do controle não pegava a cor por Bluetooth.** Dezesseis dias de
investigação fecharam. A Steam mantém o `hidraw` de cada DualSense aberto e
repinta a barra em rajada a cada conexão — 98 escritas no fio contra 6 sem ela —
e o produto pintava dentro da rajada, pela rota que perde. Agora existe um
gatilho que arma a cada evento, rearma enquanto eles chegam, e escreve cor **e**
número de jogador quando tudo sossega.

**Em co-op, só um controle virava jogador.** O ambiente que esconde os controles
físicos do jogo exige um gamepad virtual por controle, e era decidido enquanto
eles ainda subiam — o quarto ficou pronto onze segundos depois do primeiro.

### A intensidade da vibração passou a fazer o que o nome diz

Decisão dela: **Economia 0,3× · Balanceado 1,0× · Máximo 1,5×**. "Balanceado"
prometia entregar o que o jogo pediu e entregava 70%; agora entrega. "Máximo"
amplifica de verdade, e o deslizador vai até 200% para quem aceita o preço de
achatar as cenas fortes. E o produto passou a avisar quando não há gamepad
virtual nem Conexão Nativa — o estado em que a intensidade não age.

### Corrigido

- O `udevadm trigger` dos instaladores não casava dispositivo nenhum: um nó
  `hidraw` não tem `idVendor`, e no Bluetooth não existe pai USB. Numa instalação
  com o controle já conectado, a permissão nunca era reaplicada.
- O ambiente por jogo não aplicava a cobertura de gamepads virtuais.

## [0.9.3] — 2026-08-10

### O produto ficava inerte por uma decisão de ontem, e a tela não dizia

Ela relatou que o touchpad e o giroscópio não funcionavam. Medido na máquina
dela: o Hefesto estava **fora dos dois modos** — nem Conexão Nativa, nem "Jogar
pelo Hefesto" —, sem gamepad virtual e sem perfil ativo. A causa estava datada
no disco: a emulação foi desligada em **09/08 às 23:50**, um gesto legítimo que
grava opt-out permanente. Hoje ela chegou a ser ligada, mas por perfil — e
perfil não escreve preferência, por decisão. No reinício seguinte, o desligado
de ontem venceu de novo.

Sem gamepad virtual não há por onde o giroscópio chegar ao jogo. O produto
estava obedecendo, e ninguém dizia isso: a tela mostrava "Controlar o PC" — a
verdade — sem contar que aquilo vinha de uma escolha anterior que continua
valendo.

**A aba Início passa a avisar**, com as duas saídas nomeadas, e o aviso some no
instante em que o modo muda. O opt-out continua permanente e respeitado: o que
mudou foi ele deixar de ser invisível.

**E o que ela pediu já era o desenho, agora medido e escrito:** na Conexão
Nativa o jogo fala direto com o controle nos quatro recursos, e os nós de
giroscópio e touchpad têm acesso pela regra `72-hefesto-touchpad-motion-uaccess`;
com a máscara DualSense, o controle virtual carrega o giroscópio e o touchpad.
Só a máscara Xbox 360 não os tem, por limite da API daquele controle.


## [0.9.2] — 2026-08-10

### O Salvar e o Aplicar param de deixar features para trás

**O botão verde nunca aplicou o alto-falante.** O volume, o mudo e o canal
chegavam ao perfil e ao hardware quando um perfil era ativado, mas nunca pelo
AGORA: ela mexia no card, clicava no verde, e o som só mudava na próxima troca
de perfil. Agora a seção viaja — e só quando ela mexeu no som, para um Aplicar
disparado de outra aba continuar sem tocar no volume.

**O editor avançado abria com os campos vazios.** Ligar o Modo avançado depois
de abrir um perfil nunca teve de onde tirar a regra: mostrava vazio, ou pior, a
regra de outro perfil. Salvar assim gravava "só manual (nunca ativa sozinho)" —
o perfil do jogo deixaria de entrar no jogo para sempre, e sem aviso. Curado, e
com um diálogo que pergunta antes desse rebaixamento acontecer.

**Um portão que impede a próxima feature de nascer solta.** Três testes novos:
um deriva em tempo de execução o que a janela emite e o que o daemon aplica e
reprova quando uma seção existe só de um lado; um faz o caminho de ida e volta
de cada seção do perfil (gesto, salvar, arquivo, recarregar); e um lê os campos
do perfil em runtime e exige que cada um tenha caminho ou isenção com a razão
escrita.

**O que foi medido e está inteiro:** nome, regra, prioridade, gatilhos, luzes,
vibração, teclas, mouse, alto-falante, modo, modo jogo e os ajustes por
controle (o caso do Bluetooth, por endereço). **O que falta:** a seção do
microfone tem consumidor e nenhum produtor — nenhuma tela a escreve. Está
marcada como pendência que reprova sozinha quando for ligada.


## [0.9.1] — 2026-08-10

### Três coisas que estavam abertas e sem dono

**O jogador 2 deixa de ser refém do controle do jogador 1.** `coop.sync()` e
`coop.forward_all()` moravam depois do gate de conexão do primário, então um
blip de Bluetooth no controle do P1 tirava o input do P2 no meio da partida. O
co-op subiu para antes do gate — o sexto bloco a fazer essa viagem.

**O microfone entra no install em TODOS os formatos.** Os drop-ins do
WirePlumber vivem no HOME e nenhum formato os empacota; instalando por flatpak,
appimage ou deb, a entrada do controle nascia sem o promotor e o monitor da
saída vencia — o que os aplicativos gravavam era o eco, não a voz. As flags
`--keep-dualsense-mic` e `--with-wireplumber-disable-mic` continuam valendo.

**O applet do COSMIC parou de chamar de "Ligado" um microfone que perde para o
eco.** Ele tinha o mesmo furo que a janela: olhava só os drop-ins de supressão.
Um portão novo amarra as cinco superfícies que citam o nome do promotor.

**O doctor parou de acusar a escolha dela como falha.** Desde 08/08 o install
PROMOVE o microfone do controle por default, e o doctor continuava chamando de
`[FAIL]` o resultado disso — duas linhas depois de dizer `[ OK ]` sobre o mesmo
aparelho. O opt-in que existia era uma variável de ambiente, que não é opt-in
dela: agora o promotor no disco conta como o gesto que é. O alarme continua
inteiro para o caso que ele foi criado para pegar — o DualSense virando padrão
sozinho, sem promotor, com outro microfone disponível.


## [0.9.0] — 2026-08-10

> **NOTA DATADA — 10/08/2026: esta seção tem um buraco de quatro dias, e ele
> está declarado em vez de disfarçado.** O último commit a tocar este arquivo
> foi o `0b5a3a2`, de 06/08/2026. As entregas de **09 e 10/08** foram escritas
> aqui hoje (as sete seções logo abaixo). As de **07 e 08/08** — 46 commits, do
> `71727a0` ao `47a6275`, entre eles a máscara por controle, o diálogo de
> relançamento, a separação do AGORA e do DEPOIS no Aplicar, e a leva de
> Bluetooth do rádio — **continuam fora**. Quem for fechar a próxima versão
> começa por `git log --format='%h %ad %s' --date=short 0b5a3a2..HEAD`.

### O touchpad voltou a ser o touchpad do sistema, nos três modos

Achado dela em 09/08/2026, com o controle na mão: *"quando eu conecto o controle
DualSense no PC via BT ou cabo, ANTES do Hefesto, o touchpad funciona como
mouse. No Hefesto impedimos isso de funcionar em todos os modos. A ideia do
touchpad é ele voltar a funcionar assim, seja no modo nativo ou dualsense."*

Era uma regra nossa com curinga, apagando o touchpad físico do libinput em USB,
Bluetooth e no controle virtual, e **nos três modos** — inclusive na Conexão
Nativa, onde não há emulação nenhuma com que brigar, e no "Controlar o PC" com a
emulação de mouse **desligada**, que era o estado dela. **MEDIDO** no nó vivo
(`/run/udev/data/c13:68`): `ID_INPUT_TOUCHPAD=1` **e**
`LIBINPUT_IGNORE_DEVICE=1` — o dedo andava e o cursor não.

As duas brigas que a regra curava continuam curadas, cada uma pelo lado certo da
cerca. O **toque em dobro** (medido em 21/07) era o libinput enxergando dois
ponteiros alimentados por um dedo: o touchpad físico e o do vpad, que recebe os
pontos de toque copiados do report cru. Agora só o do **vpad** fica fora do
libinput, para sempre e em todos os modos — o jogo lê o touchpad pelo HID do
vpad, nunca pelo ponteiro. O **cursor engasgado** (26/06) era o Hefesto e o
libinput movendo o mesmo cursor a partir do mesmo dedo: a cura virou de
**runtime** e mora no produto — o `TouchpadReader` lê a própria flag no nó que
abriu e se cala quando o sistema é o ponteiro. Um dono por vez, decidido pelo
estado real do nó e não por um modo que o udev não tem como conhecer no
`add|change`. O vpad é reconhecido por duas âncoras de propósito: o nome
(`*Hefesto*Touchpad`, que cobre o atual e o legado) e o MAC forjado na faixa
`02:fe:*` — já foi uma mudança de nome que furou o match exato de 26/06.

**O preço foi posto na mesa e aceito por ela: as três regiões do touchpad saíram
da aba de teclas.** Com o touchpad de volta ao sistema o clique dele já é clique
de mouse, e somar a tecla faria um clique **apagar texto** sem ela pedir — o
padrão de fábrica da região esquerda era `KEY_BACKSPACE`. Listar na janela um
botão que o produto não dispara mais seria a janela mentindo. Voltar é a mesma
decisão do outro lado, e está escrita no cabeçalho da regra: o touchpad volta a
ser do Hefesto e as três regiões voltam junto — uma coisa não vai sem a outra.

**VALIDADO POR ELA** no desktop e dentro do jogo, sem dobrar.

### O teclado emulado não digitava letra, e a tela passou a dizer isso

Ela disse *"o botão emular teclado não funciona"* — e o motor funciona: 34
teclas emitidas no journal, o Alt+Tab pegou. O que não funcionava era a
**promessa**. **NENHUM dos nove atalhos de fábrica digita uma letra** (são
Super, PrintScreen, Alt+Tab, Alt+Shift+Tab, Enter, Delete e Backspace), e o
único caminho para escrever texto — o L3, que abre o teclado na tela — dependia
de um programa que o produto **não instalava, não declarava e não conferia**.

Pior: os **onze botões sem tecla eram escondidos** da lista, que por isso
parecia completa. Quem ligava "Emular teclado" via seis linhas, apertava X,
Círculo, Quadrado e o direcional, e concluía, com razão, que o teclado não
funcionava. Agora a aba mostra os vinte, diz o que **não** digita, e o L3 sem o
programa **avisa na tela** em vez de sumir.

### O produto passou a instalar o teclado na tela que ele promete no L3

Pergunta dela: *"pera, isso não deveria estar no install então? tipo sem
flag?"*. Estava certa, e o número era constrangedor: `grep -c onboard
install.sh` devolvia **zero**.

**A escolha do pacote é MEDIDA, não preferida.** Em Wayland vai o `wvkbd`; em
X11, o `onboard`. O `apt-cache show onboard` traz `libxtst6` — XTEST é **como**
ele digita, e em sessão Wayland ele abre por XWayland e as teclas só chegam a
clientes XWayland: abre e não digita, que é pior que não abrir. O
`wayland-info` do compositor dela expõe `zwp_virtual_keyboard_manager_v1` e
`zwlr_layer_shell_v1`, os dois protocolos de que o wvkbd precisa. E o `.deb`
entrega exatamente `/usr/bin/wvkbd-mobintl`, o nome que o código já procurava.

**Dois defeitos que isso revelou.** A lista de candidatos era `("onboard",
"wvkbd-mobintl")`, com o onboard **primeiro**: com os dois instalados em
Wayland, o daemon escolheria justamente o que não digita. Agora a ordem sai da
sessão viva (`WAYLAND_DISPLAY` antes de `DISPLAY` — numa sessão Wayland com
XWayland os dois estão setados). E o cache do resolvedor era **eterno**: ela
rodaria `apt install` com o daemon no ar e continuaria sem nada até o próximo
start. Ganhou prazo de 10 s, e por isso o comando dela não precisa mais de
reinício.

**Entra em todos os formatos**, e o caminho não-nativo foi respeitado:
`Recommends` no `.deb` (o apt instala Recommends por padrão — é o que atende
"sem flag") e no Fedora, `optdepends` no Arch, argumento com default nulo no
Nix, e **bundlado** no Flatpak (v0.14.3) — dentro do sandbox um pacote do host é
invisível, então sem o módulo a busca pelo binário devolveria "não existe" para
sempre, por construção. O `uninstall.sh` **não remove** o pacote: é software de
sistema.

**O doctor confere e não cura**, e a ausência tem **quatro histórias** com o
mesmo `command -v` vazio. Uma sentinela as separa: ela escolheu pular (info, não
falha), o install tentou e falhou (falha, com o motivo), o install nunca passou
(falha), ou estava instalado e sumiu — e aí o veredito diz "não fomos nós: o
uninstall nunca remove pacote de sistema". Máquina curada e máquina quebrada
deixam de imprimir o mesmo veredito.

Para quem já instalou antes disto: `sudo apt install wvkbd`, e o L3 passa a
abrir na hora.

### A aba "No jogo": o que atravessa para o jogo, recurso por recurso

Ela nomeou o buraco: *"eu sei que a aba status é uma coisa, mas isso converter
em input seja via xbox ou dualsense ou nativo é outra"*. Estava certa — a Status
mostra o controle **físico**, e não havia tela nenhuma do lado do jogo. Para
responder, a única saída era abrir o testador da Steam.

Agora há uma **linha por recurso, na mesma ordem sempre** (giroscópio, vibração,
gatilho, luz, clique do touchpad e som do controle): ela troca a máscara na aba
Início, aplica, e confere olhando duas vezes para o mesmo lugar. A aba distingue
"no jogo agora" de "parou" de "sem pedido ainda" de "a máscara Xbox 360 não tem
giroscópio" — este último apagado, não vermelho: não é avaria nossa, é a API do
controle de Xbox. E diz a verdade na Conexão Nativa, onde não há vpad para
medir.

**A vibração ganhou instrumento e revelou um defeito real:** o backend da
máscara Xbox nunca teve os contadores de força, e a aba pergunta "teve força?"
antes de "teve pedido?". Com a vibração funcionando perfeitamente no Xbox, a
tela dizia "o jogo pediu força zero em todas" — um modo inteiro era impossível
de medir, por construção. O anel dos últimos 8 pedidos crus passa a separar o
que era indistinguível: se o pedido chega e descartamos, se é o kernel se
passando por jogo, ou se ninguém escreveu.

**CORREÇÃO DE UMA AFIRMAÇÃO DA CASA:** "plays: 4, nao_nulos: 0" foi lido como "o
jogo pediu quatro vezes e veio zero". Não estava provado — o contador não sabe
**quem** escreveu, e o driver do kernel também escreve nesse canal a cada
fechamento de joystick. O que os números dizem é outra coisa: 19 escritas em
três horas de jogo, ou seja, silêncio no canal.

### A janela passou a dizer qual perfil daquele jogo não entrou — e o que ele exigiu

Ela foi jogar Ficticio03 para testar touchpad e giroscópio, e o controle veio
duplicado. O perfil `Ficticio03` estava no disco, com o `appid` certo, e **não
entrou**. O daemon sabia: quatro linhas de
`profile_select_catch_all_sem_autoridade_em_jogo candidatos=['fallback']
wm_class=steam_app_3357650`. A janela não disse nada. **O journal não é
interface.**

**A CAUSA, ISOLADA.** O critério era `window_class` **E** `process_name:
FICTICIO03.exe`, e `MatchCriteria.matches` é **AND**. Reproduzido fora do journal,
com os perfis dela e o mesmo código: como está no disco os candidatos são
`['fallback']`; tirando **só** o `FICTICIO03.exe` viram `['fallback',
'Ficticio03']`. Sob Proton o basename de `/proc/PID/exe` nunca é o `.exe` do jogo
— é o binário do wine. O AND com `process_name` não estreitava: **anulava**.

**O TAMANHO**, no journal de 30 dias dela: os perfis que o autoswitch já elegeu
sozinho — Ficticio07, Ficticio13, Ficticio04, Navegação — são **todos** identificados
por `window_class`, nenhum com `process_name`. E os cinco que só têm
`process_name` (Ação, Aventura, Corrida, Esportes, FPS) **nunca apareceram,
nenhuma vez**. Cinco perfis dela nunca ativaram, e ela não tinha como saber.

**O que entrou:** a aba "No jogo" ganha uma linha amarela com o exigido e o
observado lado a lado — *"O seu perfil 'Ficticio03' é deste jogo, mas não entrou:
ele exige nome do processo 'FICTICIO03.exe', e aqui vê 'wine64-preloader'.
Enquanto isso, vale o perfil 'fallback'."* Factual, nunca prescritiva; só as
regras **daquele** jogo (na máquina dela doze perfis "não entram" a cada janela
de desktop, todos por funcionarem como deveriam); o rótulo é o do editor ("nome
do processo"), senão a frase mandaria procurar um campo que a tela não tem. E
aparece nos três modos, inclusive no Nativo — onde é justamente o perfil dela
que ligaria o modo certo.

**O custo foi parte da entrega:** `state_full` roda a 10 Hz e
`load_all_profiles()` lê o disco inteiro — seriam ~140 JSON por segundo. Fora de
janela de jogo não toca no disco; dentro dela, cache chaveado pela tripla que o
matcher consome.

**O que NÃO foi feito, e é decisão:** o perfil dela não foi mexido — *"a vontade
na GUI prevalece sempre"*, e quem escreveu aquele campo foi ela. E nada foi
afirmado sobre o Proton no veredito do doctor: a leitura tentadora ("o
`/proc/PID/exe` é o binário do wine") não foi medida com jogo Proton aberto, e
por isso não entrou em código, em frase de tela nem em diagnóstico.

### A caixinha do jogo dela sumia porque o perfil do Ficticio03 não era candidato ao Ficticio03

Do mesmo campo, outro sintoma: *"sumiu na interface. mas sumiu na interface?"*.
A caixinha do Steam Input não sumiu — o perfil dela **deixou de ser reconhecido
como jogo da Steam**. O `_detect_steam_appid` recusava qualquer campo além da
classe; sem reconhecer, o editor abria no Modo avançado, o seletor "Aplica a:"
ia para "Vale sempre", e a caixinha — que é filha da página simples e só aparece
em "Jogo da Steam" — sumia da tela.

E a medição achou coisa pior que o sintoma: o comentário do R-12 dizia que a
recusa protegia precisão, e a precisão **não existia** — era o mesmo AND acima.
Quem impedia o catch-all de desktop de entrar por cima era o veto R-21, não a
regra dela.

O `process_name` foi **preservado** no round-trip, e isso é escolha: apagá-lo em
silêncio seria mudança que ela não pediu. Ela pode tirá-lo pelo Modo avançado —
e provavelmente deve, porque é ele que impede o perfil de ligar sozinho no jogo.
A preservação vale só quando o `appid` não muda. Fica de pé o que o R-12
protegia de verdade: regex de título junto continua indo para o editor avançado.

Um perfil dela estava afetado; os outros três de jogo da Steam (`ficticio07`,
`ficticio13`, `ficticio04`) têm só a `window_class` e sempre abriram certo.

### Também nesta leva (09-10/08/2026)

- **O acesso aos nós de entrada virou produto (OQ-6).** Decisão dela: *"touchpad
  e giroscópio devem funcionar por default em todos os modos possíveis"*. Três
  linhas de udev com TAG `uaccess` nos nós de movimento e touchpad — o que
  funcionava por **acidente** (ela estar no grupo `input`, por fora do produto)
  passou a ser instalado. Medido antes e depois no disco dela: os dois nós
  ganharam ACL da sessão, e pegou sem replug. São **15** regras udev por padrão
  agora (a 16ª, a `75`, continua só com `--disable-usb-audio`).
- **O "Modo jogo" passou a ser guardado no perfil, inclusive em catch-all.**
  Decisão dela — *"a vontade na GUI prevalece sempre"*. A recusa da janela caiu;
  o alçapão continua fechado pelo gate do daemon, que existia desde 05/08 e que
  esta recusa passou **quatro dias** duplicando. Provado arrancando o gate (o
  teste reproduz o restauro do BOOT acordando com mouse e teclado suspensos). O
  preço vai para a tela: num catch-all o valor fica no arquivo e o daemon não o
  liga sozinho.
- **O som do controle chega ao perfil — volume, mudo E canal de saída.** A
  função que gravaria isso tinha **zero chamadores desde 21/04**: ela ajustava,
  salvava, e o perfil gravava o valor **velho** — que depois voltava ao hardware
  na ativação. O gesto dela era desfeito pelo próprio gesto de salvar.
- **"Controlar o PC" deixou de entrar mudo.** O modo entrava e restaurava a
  preferência de mouse dela — que estava desligada. O daemon fazia o certo (não
  impor preferência é decisão medida do HARM-06), mas o modo cujo **nome**
  promete controlar o PC entrava sem fazer nada e nenhuma superfície dizia por
  quê. Agora a aba Início diz, e diz onde ligar. Curou junto uma frase que
  mandava para as abas "Mouse e Teclado", que não existem desde 28/07.
- **A bateria do controle passou a chegar ao jogo** — era fixa em "5%
  descarregando para sempre", e o chamador nunca existiu desde 15/07.
- **O aviso falso do co-op** ("1 jogador saiu" com os dois controles na tela
  dela) foi curado na fonte: passa a contar controle **físico** fora da mesa,
  não vpad recolhido.
- **A janela aprendeu a dizer** que um controle está ligado no rádio e o sistema
  não conseguiu adotá-lo — antes escrevia "Nenhum controle conectado" para um
  controle ligado e pareado.
- **As telas pararam de mentir:** "Cor **enviada** ao controle" em vez de
  "aplicada" (o ok significa que o report saiu, nunca que a barra acendeu), e a
  linha do rumble passa a falar no zero, que é justamente quando ela tinha algo
  a dizer.
- **O backoff do retry do `hid-playstation`** passou a cavalgar os 3 s do BlueZ
  (eram 100 ms contra uma janela de 3 s — 30x pequeno demais). A hipótese de
  25/07 caiu com nota datada: 6 de 6 abortos retentaram e nenhum foi salvo.
- **O doctor aprendeu** a detectar controle que o driver abortou, distinguindo
  órfão AGORA de aborto já recuperado, e a conferir o acesso aos nós de entrada
  — dizendo a verdade incômoda: *"funciona NESTA máquina e não funcionaria numa
  limpa"*.

### A janela morria num aviso que ela não conseguia ver

**MEDIDO em 06/08/2026 às 20h22, com ela na frente da tela.** Baixando a
prioridade do perfil "Vitória" de 78 para 0 — o gesto que o verificador desta
casa recomenda por escrito — a janela inteira parou de responder: *"interface
travou legal aqui. nem consigo fazer nada nem fechar"*. O `py-spy` pegou a
thread principal parada dentro de `dialog.run()`, num diálogo de confirmação
que **não estava visível para ela**: processo vivo, laço do GTK rodando, e
nenhum clique aceito, porque o `modal=True` põe um grab que não tinha dono
alcançável. O aviso nasceu no dia anterior, para impedir que ela perdesse
configuração em silêncio — e acabou custando a sessão inteira.

**Não eram um diálogo, eram onze.** Todos os avisos de `app/` (mais o seletor de
arquivo do Importar) abriam pelo mesmo caminho e podiam matar a janela do mesmo
jeito. Agora **todos** passam por um envelope único que (1) MOSTRA o diálogo de
verdade — `gtk_dialog_run()` nunca pediu levantamento nem foco ao compositor —
e (2) vigia: se em 1,5 s o diálogo continua inalcançável, tenta o resgate; se em
mais 2 s ainda está, solta a modalidade e responde CANCELAR por ela. Cancelar é,
nos onze, o lado que não muda nada — **o aviso continua existindo**, e a barra
diz *"O aviso não conseguiu aparecer na tela — nada foi alterado"*. O
`SIGUSR1` (que já levantava a janela) passou a levantar também o diálogo em
curso, como segunda saída. Há portão por AST: nenhum `.run()` bloqueante novo
em `app/` fora do envelope, com lista de autorizados que só encolhe. Sprint:
`DIALOGO-QUE-MATA-A-JANELA-01`.

### O experimento do controle da Sony rodou, e ele corrige metade da doutrina da casa

**MEDIDO em 06/08/2026, das 19:34 às 19:56**, com ela, um DualSense físico por
Bluetooth, a Steam aberta e três jogos abertos de verdade. **O M-04 — a suspeita
de que a exceção de Steam Input por jogo fosse decorativa — fecha POSITIVO e está
refutado:** com o global `SteamController_PSSupport` em `"0"`, o gamepad virtual
do Steam Input nasceu **só** no jogo da allowlist (Jogo Fictício 11, `2111190`) e
**não existiu** no jogo fora dela (Ficticio07, `1599660`), na mesma máquina e no
mesmo intervalo de dez minutos. O botão *"Este jogo não funciona"* entrega o que
promete, e o portão zero aberto desde 26/07 está pago.

**A frase que este projeto repete em 25 linhas de `src/` e `docs/usage/` — *"o
Hefesto sai da frente"*, e as irmãs *"sai de cena"* e *"fora do caminho"* —
descreve só metade do mecanismo.** Durante a exceção o Hefesto abre mão da
**entrada** (solta o grab e derruba o gamepad virtual) e **mantém a saída
inteira**: com o jogo da allowlist aberto, os gatilhos que ela aplicou seguraram
e o vermelho dela ficou na lightbar. É estrutural, não sorte — nenhum dos oito
chamadores de `steam_input_excecao_ativa` mora em `core/`.

E a inversão que ninguém tinha escrito: **na** lista o Hefesto perde a entrada e
**ganha** a saída (os ajustes dela vencem); **fora** dela ganha a entrada e
**perde** a saída — o Ficticio07 devolveu a lightbar ao azul da Sony e amoleceu os
gatilhos dela, porque a camada do jogo é o topo da precedência declarada. **No
rumble a política é a inversa e a usuária vence.** Logo a allowlist não é *"os
jogos com DualSense nativo"*: é *"os jogos cujo DualSense passa pela Steam"* — o
Ficticio07 tem suporte nativo e funcionou **sem** a lista.

Nenhuma linha de código mudou nesta leva: a entrega é o registro, e ele está na
sprint `CONTROLE-SONY-MEDIDO-01`. Ganharam nota datada de 06/08 a
`STEAM-QUE-DECIDE-01` (o grau da E1 e duas frases), o estudo dos dezessete
agentes (o M-04 e a seção 1.5), `docs/usage/modos.md`,
`docs/usage/jogos-e-mascaras.md` e o desenho da caixinha do jogo — cujo tooltip
proposto foi corrigido: o critério deixou de ser *"o controle duplicado"* e
passou a ser *"o jogo só reconhece o controle com o Steam Input dele ligado"*.
**Fica declarado o que não foi medido:** a versão do cliente Steam do dia (a
MORDIDA a pedia, e ela é a variável que invalida o resultado um dia), a
atribuição Steamworks contra HID direto (SUSPEITA COM MECANISMO até alguém ler
os símbolos dos binários) e a pergunta de se a Steam aceitaria o **gamepad
virtual** como o DualSense que ela entrega — que continua SEM PROVA e é outro
experimento.

### SEGURANÇA: a cura do Bluetooth estava escrita e não chegava à máquina

Achado dela em 06/08/2026, e a frase foi *"isso é importante arrumarmos e
integrarmos no install e uninstall, ótima descoberta"*. **MEDIDO:**
`/etc/bluetooth/main.conf` da máquina dela tinha `JustWorksRepairing=always`
**dentro do bloco `# >>> hefesto bluetooth >>>`** — escrito por uma versão
anterior deste próprio projeto. O repositório dizia `confirm` desde 05/08
(sprint RADIO-ABERTO-01), e o valor perigoso viveu quatro dias no disco porque
a única coisa que reescreve aquele arquivo é uma execução do `install.sh`, e não
houve nenhuma entre 02/08 e 06/08. `always` remove a última recusa do BlueZ ao
re-pareamento por Just Works de quem já tem bond — com o agente
`NoInputNoOutput`, quem clonar o endereço de um controle bondado sobrescreve a
chave sem interação humana, e o aparelho que sobe escolhe o próprio descritor
HID (pode ser um teclado).

A configuração do BlueZ ganhou **dono único**, `scripts/bluez_config.sh`, com
`aplicar`, `remover` e `verificar`. O `install.sh` agora **reconhece e corrige**
um bloco antigo do próprio Hefesto em vez de só acrescentar o novo, e trata
também a chave ativa **fora** das sentinelas — neutralizando-a com a marca
`#hefesto-desativou# ` em vez de apagá-la, para que o `uninstall.sh` possa
devolvê-la. Os dois caminhos de escrita deixaram de ser alternativos: o
`main.conf` é sempre normalizado, e o drop-in em `main.conf.d` entra **por
cima** quando o diretório existe. Antes, com o diretório presente, o instalador
anunciava `confirm` sem nunca abrir o arquivo que este BlueZ lê de fato.

Nada disso reinicia o `bluetoothd` — isso derrubaria os controles conectados —,
e o instalador passou a dizer **com todas as letras** que a mudança vale no
próximo boot. O `uninstall.sh` deixou de espalhar três backups por execução e o
`sed` que podia apagar até o fim do arquivo virou uma **recusa**.

A reescrita do `main.conf` é **atômica**: temporário no mesmo diretório e
`mv`. Antes era `install` em cima do arquivo vivo — queda no meio deixaria o
conffile **dela** truncado no meio do nosso bloco, e a partir daí `aplicar` e
`remover` recusariam para sempre. **Nenhum backup é apagado automaticamente:**
`aplicar` e `remover` só contam e reportam, e a poda virou o subcomando
explícito `bluez_config.sh podar`, que **simula por padrão**, nunca apaga o mais
antigo, nunca deixa um **estado** do `main.conf` sumir do disco (de cada conteúdo
distinto fica ao menos uma cópia, mesmo que todas estejam fora da retenção), e é
cega a backup que não seja nosso.
A primeira versão desta entrega podava sozinha e apagaria, na primeira execução,
27 dos 37 backups da máquina dela — inclusive os dois pontos de medição de um
colapso ainda **sem explicação**. Nota datada na sprint RADIO-ABERTO-01.

Três silêncios acabaram: `./install.sh --no-udev` pulava a cura do BlueZ inteira
**sem dizer uma palavra** (agora anuncia o pulo, o comando que falta e o estado
atual do disco); o `remover` devolvia `JustWorksRepairing=always` ao estado ativo
sem avisar; e o que alguém tivesse escrito **dentro** do nosso bloco (um
`ControllerMode` de fone, por exemplo) sumia sem uma linha na tela.

O `doctor.sh` ganhou o detector que faltava: **reprova** com `always` no disco e
avisa quando `confirm` está ativo com o `hefesto-bt-agent.service` fora do ar
(`confirm` depende de um agente registrado; `always` não dependia de ninguém).
E parou de atribuir a um terceiro o bloco que este projeto escreveu. O valor ele
lê pelo **dono único**, e não por um parser próprio: duas fontes para a mesma
regra é a classe de defeito que esta leva veio fechar.

A bancada nova (`tests/unit/test_bluez_config_sh.py`) roda o mecanismo de
verdade contra uma **raiz falsa** — nada em `/etc` é tocado, e a suíte não pede
root. Nota datada e a dívida do empacotamento (`assets/bluetooth/` não viaja no
`.deb`/`.rpm`/`PKGBUILD`/flatpak) estão na sprint RADIO-ABERTO-01.

**Quatro curas da verificação adversarial de 06/08 (fim do dia).** A proteção da
poda era por **arquivo** e a frase impressa prometia **estado**: com um conteúdo
repetido em N cópias e todas fora da retenção, as N saíam juntas e aquele estado
do `main.conf` dela sumia inteiro — hoje cada conteúdo distinto guarda um
guardião, e é a cópia mais antiga dele que fica. O caminho dos **drop-ins**
violava as invariantes que o próprio arquivo enuncia: gravava com
`install -Dm644` e removia com `rm -f`, sem `cmp`, sem backup e sem aviso, e um
`main.conf.d/hefesto-justworks.conf` editado à mão era destruído sem cópia
nenhuma — hoje obedece às mesmas regras do `main.conf`, com a exceção do
conteúdo idêntico ao asset **declarada** no cabeçalho. Um **backup de zero
byte** (um `kill -9` entre criar e copiar, e `SIGKILL` não tem `trap`) contava
como backup no `verificar` e na frase do `aplicar`: hoje não conta, e é
reportado como suspeito, com o nome. E o portão de paridade do **Flatpak**
olhava `scripts/build_flatpak.sh`, que é um invólucro que não lista arquivo
nenhum — hoje olha o manifesto `flatpak/br.andrefarias.Hefesto.yml`, que é quem
declara o conteúdo do pacote.

Junto, o detector do `doctor.sh` parou de ficar **cego e silencioso** dentro de
um sandbox: sem `--filesystem=host`, `/etc/bluetooth` não existe no Flatpak, e a
função caía em `info ... pulo o check` — nem WARN nem FAIL — numa máquina cujo
host tinha `always`. Hoje ela distingue "não existe" de "não consigo ver" e diz
**NÃO SEI** em voz alta. E o dono único deixou de discordar do GKeyFile em três
pontos medidos: arquivo que o parser **recusa inteiro** por uma linha malformada
não ganha mais `veredito: OK` (o BlueZ descarta a config toda, inclusive a
nossa); `CRLF` deixou de virar valor diferente (e de embaralhar a mensagem no
terminal); e `JustWorksRepairing=` vazio deixou de ser relatado como `ausente`,
porque para o GKeyFile a chave **existe**.

**As bancadas deixaram de medir a árvore de trabalho.** Um diagnóstico mediu que
as rodadas anteriores rodaram com outros processos editando
`scripts/bluez_config.sh` e `scripts/doctor.sh` ao vivo, e falha assim é
sorteada: 5 em 10 execuções, testes diferentes a cada vez. As bancadas passaram
a ler uma cópia congelada no início da sessão (`ARVORE-CONGELADA-01`), e uma
sonda **reprova o run** quando o produto muda no meio. As nove mordidas medidas
na janela contaminada foram refeitas em série e todas mordem; uma afirmação da
rodada anterior **não reproduziu** e virou bancada nova em vez de frase apagada.

### "Jogar direto (Sony)" virou "Conexão Nativa (Sony)"

Pedido dela mais de uma vez, e cumprido em 06/08/2026: *"Jogar direto é péssimo
também. Já tinha pedido pra deixarmos: Conexão Nativa (Sony)"*. O rótulo antigo
dizia o **gesto** e não a **coisa** — os outros dois dizem para onde o controle
fala ("Controlar o PC", "Jogar pelo Hefesto"), e "direto" não completava a
frase. O nome novo diz o que acontece: o Hefesto solta a conexão e o jogo fala
com o DualSense físico, sem intermediário.

Os quatro itens do editor de perfis agora leem como uma lista só: **Não mexer no
modo · Controlar o PC · Jogar pelo Hefesto · Conexão Nativa (Sony)**. A troca
alcançou as duas abas (Início e Perfis), o applet do painel COSMIC, os avisos da
aba Emulação, os tooltips do `main.glade` e a documentação.

**Só o rótulo mudou.** O id `native` continua sendo chave de perfil, método de
IPC e comando de CLI (`native on`) — nenhum perfil salvo em disco muda de
sentido. A decisão que caducou (`UX-MODE-TERMS-01`, que batizou o modo de
"Jogar direto (Sony)") ganhou nota datada onde ela mora: o comentário de
`home_actions._MODE_ITEMS` e a `docs/usage/modos.md`.

### A janela trocava o nome do perfil sozinha, e o Salvar ia para o arquivo errado

Queixa dela, e a terceira frase era a mais difícil de acreditar: *"clico em
salvar e ele salva com um nome aleatório ou de outro perfil"*. Reproduzida por
**três caminhos independentes**, todos com a mesma raiz — `_populate_editor`
reescreve o campo Nome, e quem o dispara é o sinal `changed` da SELEÇÃO da
lista, que **a própria janela emite** sem ela encostar em nada.

O "nome aleatório" não era aleatório: era o **primeiro arquivo em ordem de
carga** do diretório de perfis, que no disco dela é `acao.json` — "Ação". Um
clique em "Recarregar lista" bastava. Os outros dois caminhos eram o autoswitch
(abrir o jogo e voltar para a aba Perfis) e o diálogo do rodapé, que nascia
pré-preenchido com o perfil do **daemon** em vez do que as abas mostram — a
ponto de os DOIS botões de salvar, na mesma janela e no mesmo instante, mirarem
arquivos diferentes.

E o estrago **se auto-sustentava**: o save no perfil errado reapontava o
rascunho e zerava o baseline, então `_tem_edicao_pendente` passava a responder
"não" e **todos os saves seguintes** iam para lá.

A cura escreve um princípio: **a janela nunca troca o alvo do Salvar sem gesto
dela.** Seleção programática atualiza a lista e para por aí. São três camadas
que só funcionam juntas — a lista não se move sozinha, o editor não é repintado
por seleção que não é dela, e o Salvar mira um alvo **memorizado** em vez do
widget. Suprimir só o sinal deixaria a barra azul numa linha e o editor em
outra, e a janela perguntaria *"renomear 'ficticio07' para 'vitoria'?"* por causa
de um sinal que ninguém emitiu.

Junto, dois defeitos que a mesma medição encontrou:

- **importar um perfil comparava NOME CRU** enquanto os dois botões de salvar já
  perguntavam por SLUG. Importar um `Navegacao.json` **destruía a "Navegação"
  dela sem uma palavra na tela** — os dois ocupam o mesmo arquivo. Agora quem
  responde "quem eu apago?" é o slug, o diálogo cita o perfil realmente afetado,
  e o nome novo do "renomear" responde à mesma pergunta (senão a colisão entrava
  pela porta dos fundos);
- **a guarda da própria cura falhava ABERTO.** O `except` de "há edição
  pendente?" lia *"não sei"* como *"não há trabalho a proteger"*, e com ele o
  defeito inteiro ressuscitava. Para uma guarda cujo único trabalho é proteger
  trabalho não salvo, o default é FECHAR: um falso "sim" custa um clique, um
  falso "não" custa o trabalho dela.

**A janela também passou a falar.** Quando o tique de 2 Hz reconcilia o rascunho
com o perfil ativo — troca legítima, não havia nada a perder —, ela diz para
onde o Salvar aponta agora. O silêncio era a metade não medida do defeito:
recarregar calado é seguro para os dados e enganoso para ela.

### O co-op deixou de ser uma opção — e o botão que sobreviveu à decisão saiu

Ela pediu, e não foi a primeira vez: *"Independente do que escolhermos, todos e
tudo no Hefesto tem que tá com o permitir co-op ligado. Eu já havia pedido pra
removermos até o botão da aba Início e tirar essa seção de lá também, já que
isso não faz sentido — afinal, se eu conecto 4 controles no PC eu espero, com 4
pessoas jogando, que cada um controle o próprio personagem. Ninguém esperaria
controlar o mesmo personagem com cada controle."*

O pedido virou sprint em 03/08 e **o artefato sobreviveu à decisão** — a mesma
família do `0x08` e do `common[8]`. Agora:

- **o piso nasce ligado.** `DaemonConfig.coop_enabled` era `False` "para
  preservar o uso de reserva/troca de controle"; esse motivo caducou por decisão
  dela (quem quer um controle de reserva o deixa desconectado). O boot deixou de
  reler o opt-out do disco: o piso tem UM dono, e por isso arrancá-lo agora
  reprova — antes, o `run()` forçava `True` e a cura tinha um sósia;
- **`coop.set {enabled:false}` recusa em voz alta**, preservando a FORMA do
  retorno (`players` continua lá — a CLI o lê). `coop off` explica em vez de
  desligar, e sai com código 2: um `0` silencioso faria um script achar que
  desligou;
- **o perfil parou de governar.** O campo `mode.coop` continua **aceito e
  ignorado** — tirá-lo do esquema faria todo perfil que o traz falhar na
  validação, inclusive dois presets de fábrica;
- **o botão "Preparar co-op" saiu da aba Início**, com a seção "Jogar
  acompanhada" inteira. Era o único conteúdo Glade daquela aba, que agora é 100%
  código. No lugar fica a frase que conta os jogadores, com a contagem vindo do
  `state_full` — e externos nunca viram jogador de co-op.

**O gesto de recuperação ganhou dono ANTES de o botão sair**, e essa ordem é a
entrega: "Renumerar agora" virou **"Reconciliar jogadores"** e passou a rodar o
ciclo forçado do co-op (IPC novo `coop.sync`) antes de compactar a numeração.
Sem isso, tirar o botão tiraria dela o único gesto capaz de trazer de volta o
jogador cujo grab foi recusado ou cujo vpad morreu sem que `/dev/input` mudasse.
O botão também **deixou de ser desabilitado com o jogo aberto** — é justamente
em partida que o jogador cai; agora ele fica de pé e a frase explica que só a
numeração espera o jogo fechar.

**O que NÃO mudou uma linha:** o mecanismo. Grab por jogador, vpad por jogador,
player-LEDs, numeração — e a suspensão por Steam Input (`CoopManager.disable()`),
que nunca dependeu da flag e é por isso que o co-op volta sozinho quando o jogo
fecha.

## [0.8.0] — 2026-08-02

### Sete presets de gatilho que não faziam absolutamente nada

Ela mediu pelo tato, na aba Gatilhos: *"rígido e desligado sem diferença"*,
*"resistência nada também"*.

Estava certa, e a causa era pior do que parecia. `RIGID_B` — o modo que três
presets mandavam — vale `0x05`, que é **literalmente o OFF** do bloco de
gatilho: eles mandavam o controle DESLIGAR o gatilho achando que o endureciam.
Outros quatro mandavam um modo oficial correto **sem o bitmask de zonas
ativas**, e o firmware honra isso fazendo nada.

Os sete passaram a mandar o modo oficial certo, com as zonas e as forças no
formato que o firmware espera (3 bits por zona, valor `força - 1`).

**E os seis que ela aprovou não mudaram um byte.** Perguntada se Arco, Galope e
Metralhadora eram iguais entre si, ela respondeu *"eles são bem diferentes
viu"*, e depois: *"cara, as duas temos nomes perfeitos, pq essa é a sensação de
usar ambas"*. Os parâmetros deles deixaram de ser implementação e viraram dado,
travados byte a byte num teste — se uma refatoração reprovar ali, a refatoração
está errada, não a sensação.

O `CALIBRATION = 0xFC` saiu da enum e o preset "Personalizado" passou a recusar
`0xFC`-`0xFE`: eles corrompem o estado do gatilho, e só sai desligando o
controle.

### A aba Status diz o que CHEGA ao jogo, e não o que existe

A pergunta que abriu a leva: *"não sei se o alto-falante, giroscópio, microfone
e touchpad — todas as features — na hora de jogar um jogo na Steam se elas vão
estar funcionando"*.

Até aqui a aba mostrava que o sensor EXISTE. Todos os contadores do payload
eram cumulativos — um painel sobre eles diria "já funcionou uma vez" e ficaria
verde para sempre depois do primeiro acerto.

Cada gamepad virtual passou a carimbar **quando** cada coisa aconteceu pela
última vez, e o card ganhou uma linha:

```
No jogo agora: giroscópio (~194 Hz), vibração, luz · sem pedido ainda: gatilho, clique do touchpad.
```

Com máscara Xbox ela **explica** em vez de parecer quebrada (*"o controle de
Xbox não tem esses dois"*), e em Modo Nativo diz que o jogo fala direto com o
controle. Nenhuma frase afirma que o jogo consumiu o dado — isso depende de
qual SDL o jogo carregou, e há teste só para esse vocabulário.

### O "tremendo sem parar" tem cura, e não só mitigação

O comentário do código dizia, desde julho: *"isto é MITIGAÇÃO, não a cura"*.

A cura estava no SDL: ele liga um bit de haptics só quando há rumble, e ao
**parar** manda um report com todos os flags zerados — que era exatamente o
report que o filtro de vibração descartava. O motor girava até alguém desligar
o controle.

O teto de silêncio continua lá: ele cobre as causas desconhecidas.

### O alto-falante ganhou os 60% de curso que estavam inertes

Ela mediu: mudo até 38, satura em 102. A causa não era ela quebrando nada — era
o registrador de volume lutando contra um ganho de entrada no valor padrão. O
kernel escreve **três** campos para o alto-falante soar; este projeto escrevia
um.

O pré-amplificador entrou, com a mesma disciplina de posse do volume (quem
assume um assume o outro, e "Soltar" devolve os dois). E a **rota** foi
exposta: `rota=2` manda o canal esquerdo para o fone/TV e o direito para o
alto-falante do controle — o caso que ela descreveu com o Zelda, em um byte.

### O botão do microfone parou de mutar o microfone de outro aparelho

Com o controle no Bluetooth, o DualSense não tem placa de som nenhuma. A fonte
padrão do sistema era outra coisa — nesta máquina, o microfone da placa-mãe — e
o botão do controle alternava aquele, com o LED do controle refletindo um
estado que não era dele.

Agora ele só age quando a fonte padrão É o controle.

### A escolha de máscara dela para de virar Xbox sozinha

Um perfil pode dizer "mantém a máscara atual". O editor convertia isso em
"Xbox" nas duas pontas: ela abria um perfil sem opinião sobre máscara, salvava
qualquer outra coisa nele, e o perfil passava a **exigir** Xbox — apagando
giroscópio e touchpad naquele jogo.

E o preço do Xbox passou a aparecer **onde ela escolhe**: o mouse sobre o botão
diz o que aquela máscara custa, com o texto que já existia na aba Início.

### A aba Status, do jeito que ela pediu

O frame "Estado" saiu da tela e o que sobrava dele entrou no card: perfil
ativo, Hefesto e a bateria ao lado da linha do giroscópio. L3 e R3 saíram da
linha de valores e viraram marca d'água no centro do analógico.

Com dois controles, os cards ficam **um em cima do outro** com rolagem, e não
lado a lado. E os textos da interface passaram a começar com maiúscula.

### Miudezas que valem

- o gamepad virtual passou a se chamar `DualSense Wireless Controller (Hefesto
  P1)` — jogos casam por essa substring sob Proton;
- o byte de detecção de fone/microfone passou a acompanhar o controle físico em
  vez de sair fixo;
- `test trigger --raw` recusa quando o daemon está no ar, em vez de imprimir
  "trigger aplicado" sem ter aplicado;
- o botão da rota de som parou de sumir da tela quando um segundo controle é
  plugado.


## [0.7.0] — 2026-08-01

### A aba Status que ela chamou de feia

Ela mandou o print e a frase: *"tá absolutamente muito feio"*. Eram duas linhas
de conteúdo que não conversavam — a de cima (gatilhos e giroscópio) dividia o
card ao meio por conta própria, e a de baixo (touchpad, analógicos, microfone,
glifos) tinha divisórias em outros lugares.

A medição mostrou que **as divisórias certas já existiam**: a metade esquerda
da faixa de baixo vai do touchpad ao analógico direito, e a direita vai do
microfone ao último glifo. O que faltava era alguém que as carregasse. Agora a
linha de cima herda essas duas metades, e o L2/R2 e o giroscópio esticam até
elas — alinhamento **exato** na janela de projeto, e 4px na tela maximizada, que
é a borda da moldura.

O número do giroscópio mudou de lado no caminho: com o desenho esticado a
640px, um valor ancorado na borda direita ficaria a meio card do "X" que o
nomeia. Ele agora fica logo depois da letra do eixo, e os três valores ficam
alinhados entre si em qualquer largura.

**O botão de som mudou de casa**, a pedido dela: saiu do frame Estado e foi
para o bloco "Alto-falante" do card, no lugar onde estava escrito "não
ajustado" — que subiu para o título do bloco ("Alto-falante · 71 %"). Ele
continua sendo UM botão, reparentado para o card do primeiro controle: a saída
padrão do sistema é um fato global, e dois cards não podem ter dois botões para
um interruptor só.

**"sem dado" saiu dos dois botões** — o do alto-falante e o do microfone. Não
era rótulo de ação: era a janela escrevendo "não sei" dentro de um botão, no
lugar onde deveria dizer o que o clique faz. Agora eles se chamam pela ação e
nascem cinzas enquanto não há leitura; a dica explica o porquê.

**O frame Estado tem três linhas**, e a última é a bateria em largura inteira.
Duas armadilhas apareceram na bancada e as duas estão curadas: o
`GtkProgressBar` centra o próprio texto (numa barra de 1244px o "75 %" ficava a
609px de cada borda — o mesmo defeito que ela apontou nas barras de L2/R2), e
uma célula de grade nunca é mais larga que suas colunas, então pedir largura
inteira de dentro da grade fazia a coluna de valores voltar aos 1242px que a
LARGURA-01 tinha curado.

### A máscara Xbox diz o que custa

Ela perguntou se alto-falante, giroscópio, microfone e touchpad funcionam
dentro de um jogo da Steam. A auditoria mediu, e a resposta tem duas metades.

Microfone e alto-falante **não passam pelo gamepad virtual** — são PipeWire, e
valem em qualquer máscara. Giroscópio e touchpad só chegam ao jogo pelo espelho
do gamepad, e o espelho só existe no backend `uhid`: com a máscara **Xbox 360**
eles **não existem na API**. Não é defeito, é o controle de Xbox não ter esses
dois.

O que faltava não era código de sensor, era etiqueta de preço — e seis dos oito
perfis de jogo desta casa pedem máscara Xbox. Agora a aba Início diz, embaixo do
seletor, o que se perde com Xbox e o que **continua** funcionando (vibração,
microfone e alto-falante), porque a pergunta citou os quatro juntos e um aviso
pela metade manda caçar problema no lugar errado.

A leva da janela que respira, mais quatro pendências que atravessaram três
releases. Ela pediu *"procure por melhorias de ui ux em cada aba da interface,
conclua as próximas pendências em aberto"* — e o que a auditoria aba a aba
encontrou não foi regra nova: foi a lista de regras que esta casa já tinha
escrito e não tinha terminado de aplicar.

### O quadrado vermelho ao lado dos interruptores sumiu

Havia um pequeno quadrado vermelho grudado em cada um dos quatro `GtkSwitch` da
janela — na aba Sistema, ao lado de "Ligar junto com o computador"; na aba
Perfis, ao lado de "Modo avançado". Parecia sujeira do tema e era um ícone
quebrado de verdade.

Todo `GtkSwitch` do GTK3 tem dois nós internos que pedem os ícones
`switch-on-symbolic` / `switch-off-symbolic`, e **nenhum tema de ícones desta
máquina os resolve** — nem `breeze-dark`, nem `Adwaita`, nem `hicolor`. Falhando
a busca, o GTK pinta o `image-missing` do tema ativo, que no breeze-dark é
literalmente um quadrado de borda vermelha.

O experimento que fechou o diagnóstico renderizou um switch com e **sem** o CSS
do projeto, e com o tema stock: o quadrado aparece nos três casos. A cura
(`-gtk-icon-transform: scale(0)`) foi a quarta tentada — `color: transparent`,
`-gtk-icon-source: none` e `opacity: 0` não alcançam um ícone colorido. O teste
que a trava **conta pixels vermelhos** numa renderização offscreen, nos dois
estados do interruptor.

### A janela devolveu a largura que os botões tomavam

`homogeneous=True` numa fileira de botões dá a **todo** botão a largura do maior
rótulo. A casa escreveu isso em 25/07, repetiu em 27/07 e de novo em 29/07,
aplicou em três fileiras — e a propriedade sobrevivia em **sete**. O "Auto" da
aba Rumble, quatro letras, recebia 459px. As sete caíram.

Junto vieram as outras três regras que estavam pela metade: teto de comprimento
de linha em seis parágrafos (o maior tinha **1869px** de linha, ~230 caracteres,
na única aba sem teto de página), teto de largura nos cinco controles que a
tabela da LARGURA-01 tinha deixado para trás, e a lista de atalhos da aba
Navegação, que esticava 827px para seis linhas e largava os botões Adicionar e
Remover no pé da janela.

E a aba Gatilhos ganhou o que ela tinha pedido por escrito: os botões no rodapé
das colunas, no lugar dos ~770px de vazio que sobravam dentro de cada moldura.

**Uma medição corrigiu o próprio conserto.** O teto de linha sozinho não fez
nada — o retrato "depois" mostrou o parágrafo de 1869px intacto. Em GTK3 essa
propriedade limita o que o widget *pede*, e o pai segue esticando; é o
`halign=start` que faz a alocação parar. Com os dois juntos, a linha caiu para
~975px. Nenhuma leitura de código teria pego isso: foi a foto.

### As métricas ganharam a chave que a decisão prometia

O endpoint Prometheus dependia de `metrics_enabled`, e **não havia variável,
flag ou arquivo que ligasse esse campo** — o daemon construía a configuração sem
ele, então o default `False` vencia sempre e subir as métricas exigia editar o
código. A ADR-016 tinha decidido "opt-in via config ou env" em 25/07; a metade
"env" nunca foi escrita.

Agora `HEFESTO_DUALSENSE4UNIX_METRICS_ENABLED=1` liga, e
`HEFESTO_DUALSENSE4UNIX_METRICS_PORT` escolhe a porta — porque ligar sem poder
escolher a porta seria meia-chave para quem já tem a 9090 ocupada. A gramática é
a mesma dos plugins de propósito: só `"1"` liga, e porta inválida cai na
configuração em vez de derrubar o daemon.

### O botão que já tinha saído levou o código junto

O handler `on_emulation_open_toml` continuava vivo e registrado, sem nada que o
chamasse — o botão dele saiu do glade em 26/07 e a decisão sobre o Python ficou
escrita ali, à espera de dono. Ele criava, no diretório de configuração dela, um
`daemon.toml` com cara de configuração que o daemon não lê. Enquanto o código
existisse, bastava reconectar o nome para o arquivo fantasma voltar a nascer.

### A página de entrada parou de afirmar um número errado

O `README.md` dizia que o daemon é construído com "três parâmetros" desde que o
quarto nasceu, em 29/07. As outras três páginas que afirmavam o mesmo já tinham
sido corrigidas; o README ficou de fora por processo, e o próprio teste
registrava a isenção por escrito. Ele entrou na contagem — agora o teste o
guarda também.

### Achado registrado: reextrair as traduções destrói tradução manual

Rodar `scripts/i18n_extract.sh`, que é o caminho documentado, foi medido nesta
leva: das 37 traduções que saem, 34 são entradas que levas anteriores
adicionaram **à mão** — entre elas as quatro que a janela usa para dizer
*"Aplicado, menos: luzes, gatilhos."* Elas não passam por `_()` no ponto de
declaração, então o `xgettext` não as vê e o merge as marca como obsoletas.

Esta leva trocou as strings à mão nos três catálogos e deixou o achado escrito.
O conserto de verdade é da faixa de i18n.

## [0.6.0] — 2026-08-01

A leva do alto-falante. Ela pediu *"a ideia é concluirmos tudo que está pelo
caminho de autofalante para demais restantes"*, e as duas sprints do som
estavam paradas em PROPOSTA desde 29/07 — cinco entregas desenhadas, zero
linhas de código. Onze agentes trabalharam com escopos de arquivo disjuntos, e
três deles voltaram dizendo que a sprint estava errada.

### O alto-falante ganhou controle, e o preço está escrito na tela

O volume do controle tem **três camadas** e a janela só alcançava a do meio —
justamente a única sem leitura e com preço. O bloco "Alto-falante" era uma
barra e um rótulo que só sabia dizer `não ajustado`; a função que mandaria o
volume estava exportada na ponte e **não tinha um único chamador no produto**.

Agora ele tem controle deslizante, botão de mudo e devolução da posse. O preço
fica na dica, antes do clique: a partir do primeiro ajuste o Hefesto manda o
volume do alto-falante **e do fone** em todo report, e o DualSense não devolve
esse valor — depois disso quem manda é a janela, até `Devolver` ou desconectar
o controle.

Três armadilhas medidas viraram guardas, e cada uma tem um teste que reprova se
a guarda sair:

- **chamada sem volume toma a posse e manda ZERO.** O estado publicado vira
  `{'volume': 0, 'muted': True}` — por isso o valor é sempre explícito, em toda
  a cadeia;
- **o botão de mudo nasce insensível** enquanto não há volume conhecido. Um
  mudo como primeira escrita trancaria o alto-falante em zero, e o próprio
  botão não teria como soltá-lo, porque o desmudo restaura uma preferência que
  vale zero;
- **a devolução limpa a preferência** e recusa um mudo posterior. Sem isso, um
  `Ativar` depois do `Devolver` ressuscitaria o volume antigo e retomaria a
  posse sem ninguém pedir.

Uma correção de fato ao que estava escrito no protocolo: a posse é por **byte e
por bit**, não por bloco. Mexer no volume pela janela **não** mata o botão de
microfone do controle — são bits diferentes.

Há também `hefesto speaker` na linha de comando (`status`, `volume`, `mute`,
`unmute`, `release`), com a mesma guarda da interface: sem volume conhecido, o
mudo é recusado com a mensagem que diz o caminho.

### O selo que diz quando é o sistema que está mudo

Com o alto-falante do sistema mudo, mover o controle deslizante não produz som
nenhum — e a tela não tinha como dizer isso. São duas verdades diferentes, e a
que decide se sai som é a do PipeWire, não a do registrador do controle.

O bloco agora acende um selo `saída muda` quando a leitura do sistema diz isso,
e **nada** quando não há como saber — "não sei" nunca vira "está mudo". Com
mais de um controle no cabo o selo não acende em ninguém, de propósito: o nome
do dispositivo de áudio do DualSense não carrega identidade, e apontar o card
errado seria pior que calar.

O selo informa e nunca conserta, pela mesma disciplina do `doctor`: o
alto-falante mudo pode ser escolha de quem usa.

### O alto-falante por perfil, sem tomar posse de quem não pediu

Seção `speaker` opcional no perfil, com volume obrigatório. Perfil sem a seção
significa **sem opinião**: ativá-lo não toca no volume e, principalmente, não
toma a posse — tomar posse por um perfil que não pediu nada é o hábito que
produziu *"a config que eu deixo nunca é respeitada"*.

Duas coisas que a entrega exigiu resolver antes de existir:

- **as seções nulas saíram do arquivo salvo.** O gravador emitia
  `"mouse": null, "mic": null, "mode": null` em todo perfil, e acrescentar mais
  uma faria um binário antigo rejeitar **todos** os perfis num downgrade;
- **a trava manual ganhou a categoria de áudio**, para o autoswitch não pisar o
  ajuste feito à mão na troca de janela. O applier de perfil fala direto com o
  backend justamente para **não** armar essa trava — se armasse, o perfil
  funcionaria uma vez e nunca mais, em silêncio.

### O clique do touchpad chega ao jogo

A sprint dizia que faltava uma linha de fiação no controle virtual. Medido: o
clique **já chegava ao processo** — o leitor do controle físico tinha o byte na
mão e o descartava, porque copiava só a fatia do giroscópio.

O clique agora é entregue por borda, e não de carona na janela do movimento:
aquela janela deduplica e limita por taxa, e um controle parado engoliria a
pressionada. As duas armadilhas do desenho seguem preservadas — o cursor não
anda enquanto o dedo desliza dentro do jogo, e o nó do controle virtual segue
fora do gerenciador de entrada do desktop.

Nada precisou mudar no co-op: o leitor por jogador que o daemon já subia passou
a carregar o clique de graça, e é por isso que o jogador 2 funciona com a
janela do Hefesto fechada.

### A capa do projeto parou de mentir

O emblema de versão dizia `0.4.0` com a 0.5.0 publicada, e o de testes dizia
uma contagem que envelhecia a cada leva. A causa era a mesma: dois literais
pintados à mão que nenhum portão cobria.

O emblema de versão virou alvo do verificador. O de testes **deixou de declarar
contagem** e passou a declarar um piso — porque não existe um número: a coleta
varia com o ambiente (um módulo que precisa de biblioteca ausente contribui
zero), e um portão que comparasse com a coleta reprovaria no runner por estar
num runner. O piso só reprova quando a suíte encolhe abaixo do que a capa
promete, que é exatamente quando a capa passa a mentir.

### O portão de anonimato deixou de aprovar no escuro

O portão que audita mensagens de commit engolia o erro do `git log` e, com a
saída vazia, aprovava. **Um comando que falha era indistinguível de "nada a
auditar"** — e num push de branch nova ou force-push o intervalo já nasce
degenerado.

Agora "não havia o que auditar" e "não consegui auditar" são coisas diferentes,
e a segunda reprova. O teste extrai o script do próprio arquivo do portão e o
roda no mesmo interpretador do runner, contra um repositório de mentira.

### A documentação parou de descrever outro programa

O verificador de referências passou de uma regra para três: variáveis de
ambiente e métodos de comunicação citados na documentação agora são conferidos
contra os que **existem no código**, lidos da árvore sintática. Documentos de
processo ficam fora do escopo de propósito — são foto datada, e cobrar deles
seria cobrar o diagnóstico de conter o diagnosticado.

Uma isenção por nota datada foi necessária: sem ela o portão reprovava
justamente quem fez a correção certa, porque uma nota de verificação **precisa**
nomear a coisa morta que está corrigindo.

Junto vieram quatro contagens erradas em páginas de uso e em registros de
decisão, e uma grafia de caminho que só sobrevivia num deles.

### A aba Lightbar parou de culpar o daemon

Quando uma seção falhava ao ser aplicada, a aba dizia *"o Hefesto pode estar
desligado"* — mandando procurar o problema no lugar errado com o daemon vivo. A
informação de qual seção caiu morria na ponte, que devolvia só sim ou não.

A cura foi aditiva de propósito: o valor de sim-ou-não é contrato, e trocá-lo
por um dicionário faria qualquer chamador não migrado voltar a dizer "aplicado"
para um caso em que nada entrou.

### Menores

- A janela ensinava a ir configurar controle na Steam — instrução que deixou de
  ser verdade quando o projeto passou a resolver isso sozinho. Dois avisos de
  diagnóstico também apontavam para um botão que não existe mais com aquele
  nome, e um terceiro mandava rodar um botão que **não** instala a cura de que
  fala.
- Um verificador novo compara o vocabulário das quatro superfícies de
  interface, para a próxima renomeação não deixar três delas para trás. Ele já
  nasceu com um achado: a divergência maior não é entre a janela e o painel, é
  a **janela contra si mesma** — duas abas listam os mesmos modos em ordens
  diferentes.
- Dois identificadores de sprint citados de dentro do código-fonte, e que não
  tinham documento, ganharam um.
- A documentação do controle virtual afirmava que ele não repassa giroscópio, o
  que é falso há várias levas.

## [0.5.0] — 2026-07-31

A leva da auditoria. Ela pediu *"estude e audite o projeto, sua documentação,
suas regras e afins"*, e no meio da rodada *"veja o que ficou pelo caminho em
termos de sprints"*. Treze agentes mediram o projeto inteiro — nove auditores
particionados por área e quatro verificadores independentes com poder de
reprovar. Dos oito achados classificados como graves, o verificador confirmou
cinco e **reenquadrou três**: nenhum era invenção, eram fatos reais com moldura
errada.

### O instalador voltou a rearmar as curas de módulo

Quatro portões do `install.sh` testavam permissão de escrita (`-w`) num arquivo
que pertence ao root. Como a regra desta casa é instalar **sem** sudo, o teste
era sempre falso e os quatro blocos nunca rodavam. O efeito: o ciclo de
desinstalar e instalar desligava seis curas de conexão em silêncio, até o
próximo boot — foi o que ela sofreu em 26/07.

A correção existia pronta num commit que vivia só na linhagem descartada, e foi
portada por releitura, nunca por cherry-pick. **Provado no hardware dela:** o
ciclo real `install → uninstall → install` rodou nesta máquina, e o log agora
imprime as três linhas que antes nunca apareciam — `feature_retries`,
`ds4_short_pairing_info` e `ds4_synthetic_mac` aplicados a quente.

O mesmo ciclo mostrou a simetria fechada: as fontes, que o desinstalador nunca
removia, saem; e a configuração dela fica, que é o certo.

### A aba Status ocupa o espaço que sobrava

Pedido dela, à 1h34 da manhã, olhando a janela maximizada: *"tem muito espaço
vazio aqui, dava pra aumentar a largura do touchpad e lightbar e do microfone e
alto falante pra ocuparem os espaços laterais vazios"*.

O teto elástico já fazia o card crescer com a janela, mas os desenhos dentro
dele continuavam parados no tamanho do piso. A cura separa mínimo de natural: o
mínimo é o de sempre, e o natural cresce. Medido na tela — touchpad, lightbar,
medidor do microfone e alto-falante saíram de 180 para 360 pixels, e o vão entre
blocos caiu de 148 para 28. O piso do card não subiu um pixel e o card compacto
ficou idêntico.

O teto elástico também chegou às seis abas que faltavam, e a barra de bateria
parou de pintar 1242 pixels para dizer dois dígitos.

### A janela parou de mentir em quatro lugares

A reconciliação do rascunho ficava presa para sempre se o daemon engasgasse no
instante errado: as abas passavam a editar e o rodapé a salvar o perfil
**anterior**, sem aviso nenhum. Os dois medidores mais quentes identificavam a
aba por índice de página, contra a regra que a própria casa escreveu. O botão
"Restaurar Padrão" estava morto em qualquer instalação empacotada. E salvar
perfil comparava o nome digitado em vez da identidade em disco, então
"Navegacao" sobrescrevia "Navegação" sem a pergunta que a interface promete.

### O sinal de jogo ganhou de volta uma perna

Medido ao vivo, com o jogo dela rodando: a autoridade de exibição se apoiava numa
evidência só. O marcador do wrapper nunca é escrito, porque o jogo dela não passa
pelo wrapper; e a regra de perfil não contava, porque o probe recebia apenas a
classe da janela, enquanto os perfis dela casam por título. Agora o probe recebe
o título e o executável, e perfil casado por título volta a valer como evidência.

### A sala limpa saiu do papel

O `NOTICE` parou de mentir por omissão: os três drivers de kernel GPL-2.0
embarcados em `assets/dkms/` agora estão declarados, e o `LICENSE` e o `README`
dizem "MIT, exceto `assets/dkms`". Entrou também a guarda que **recusa** valor de
curva sem proveniência — com a mordida provada arrancando cada validador,
rodando a suíte e restaurando com hash conferido.

Os rótulos dos dezenove modos de gatilho perderam o nome em inglês entre
parênteses, por decisão dela e pela regra R2. Dois ficaram, com exceção nomeada
que não cresce nem envelhece: "Arco" e "Arma" sozinhos são ambíguos, e a palavra
é dela.

### Documentação

As receitas que quebravam na primeira colagem foram corrigidas: o primeiro
exemplo do guia de perfis ensinava um modo que o daemon rejeita, e as duas
receitas de ligar plugin do ADR-017 eram vias mortas. O AppStream anunciava esta
versão com a data e o texto da anterior, e a 0.3.0 havia sumido da série — as
duas coisas curadas, com o verificador de versão passando a conferir também a
**data**.

Onze sprints novas, o estudo da auditoria e o índice das ondas — separado por
quem precisa estar presente.


## [0.4.0] — 2026-07-30

Três levas conduzidas por agentes com arquivos particionados e um verificador
independente com poder de reprovar — e ele reprovou duas delas.

### O R1 parou de trocar de aplicativo dentro do jogo

A queixa: *"inicio o jogo e ele quando aperto r1 muda de app ao invés de
funcionar no jogo"*. `r1` é `Alt+Tab` no mapa de teclado emulado, e a emulação de
teclado **não tinha interruptor**: nascia ligada, sem persistência e sem chave na
janela, enquanto o interruptor que existia governava só o mouse.

O que abria a porta dentro da partida era a própria proteção do Steam Input:
quando um jogo da allowlist abre, o vpad é suspenso de propósito — e a exclusão
mútua do laço lia essa **ausência como permissão** para a emulação de desktop
entrar. Com o gate fechando enquanto o R1 estava segurado, o `KEY_LEFTALT` ficava
preso (18 s e 33 s medidos no journal), e quem soltava era o clique dela no
"modo jogo".

- Interruptor próprio para o teclado emulado, com flag persistida e método IPC.
- A exclusão mútua pergunta se há jogo no controle do desktop, e o predicado só
  ESTREITA o gate — nunca o alarga.
- Borda de episódio com flush: a tecla presa é solta na hora, e sair do jogo não
  produz Alt+Tab fantasma.
- Recusado com teste-cadeado: condicionar o gate ao `display_authority`, que é
  sticky e cai sozinho ~30 s depois com o jogo ainda aberto.

### O perfil passou a guardar as outras abas

Modo, máscara, co-op e "modo jogo" iam só para o estado vivo do daemon; o Salvar
reemitia a fotografia do boot por cima. Os cinco gestos das abas Início e
Emulação agora registram no rascunho — **sem aplicar**, com portão por AST
provando que nenhum escritor dispara IPC. Ligar o "modo jogo" em perfil
"vale sempre" é recusado com aviso: seria alçapão de mão única.

### O microfone voltou a gravar a voz, não o alto-falante

`pactl get-default-source` devolvia o **monitor da saída do próprio controle**. O
`doctor.sh` dava `pass` explícito para qualquer fonte com "monitor" no nome, e o
`install.sh` reaplicava a cura **refutada** a cada instalação. Medido no
hardware: o perfil analógico é `available: no` e forçá-lo dá source sem porta de
captura — 327.680 bytes de silêncio digital, pico 0; no `iec958` a mesma gravação
deu pico 4606.

### Empacotamento e portões

- O caminho de ativação do `.deb` estava **morto**: o espelho de regras udev
  parava na 81 e o helper aborta exigindo as 14. Sem grupo, sem broker, sem DKMS.
- `hefesto-hid-playstation` sobrevivia ao `apt remove` com `AUTOINSTALL=yes`.
- Spec do Fedora não compilava; flake Nix quebrava nas regras 73/74, removidas.
- Epoch nos três gerenciadores: 0.4.0 é downgrade de 4.0 e o upgrade era recusado.
- Flatpak com versão no nome do bundle e semeando os perfis default.
- `--default-branch` **não existe** no `flatpak build-bundle`: a release inteira
  teria falhado.
- O hook de acentuação checava **um** arquivo de N, em silêncio.
- Força 8 do gatilho virava 0 (empacotamento de 3 bits), com teste tautológico.
- `--no-systemd` atropelava a resposta dela; `--help` escondia flag real.
- Blocos de paridade DKMS davam falso-verde com dois greps independentes.

### Documentação

README, quickstart e flatpak mandavam clonar uma branch parada dois lançamentos
atrás. Agora apontam para a tag. Seção nova sobre o **controle no cabo USB**, com
o que muda entre cabo e rádio — inclusive o custo medido de ~35% dos relatórios
de input quando o microfone sobe por Bluetooth.


## [0.3.0] — 2026-07-28

**A leva do que desfazia o trabalho dela.** Quatorze agentes leram o repositório
inteiro e mediram a máquina em uso; o que saiu da leitura foram quatro defeitos
críticos, três deles a mesma queixa antiga vista de ângulos diferentes: *"a
config que eu deixo nunca é respeitada"*. Todos foram curados, cada um com teste
provado por arrancamento e com validação na tela — a regra `PROVA-DE-TELA-01`,
escrita em 27/07, foi aplicada pela primeira vez.

O tema desta versão é **a janela parar de afirmar o que não aconteceu**. O
rodapé dizia que aplicou com as sete seções falhando; o aviso do cadeado era o
registro do que foi pedido uma vez, não do estado; o desempate entre perfis não
era critério, era a ordem alfabética do nome do arquivo; e 737 testes de
interface passavam contra um GTK de mentira.

### Corrigido

- **O desempate entre perfis deixou de ser o alfabeto.** Em empate de
  especificidade e prioridade, o perfil que já está ativo vence — nos dois
  seletores, o da aba e o do sinal de jogo. Antes, `sorted(glob())` mais um
  `sort` estável faziam a ordem do nome do arquivo decidir qual configuração
  valia.
- **Salvar um perfil pela janela parou de rebaixá-lo.** `match` e `priority` só
  são reescritos quando ela mexeu neles, e "mexeu" conta pelo gesto, não pela
  coincidência de valor. Era o mecanismo que apagava conserto manual: um perfil
  de jogo com prioridade 100 amanhecia catch-all com prioridade 0.
- **O teto da escala de prioridade subiu de 100 para 200.** Com o catch-all da
  mantenedora em 100, não existia número escolhível pela janela que vencesse.
- **`profile.apply_draft` parou de responder sucesso incondicional.** As seções
  que falham sobem em `failed` e o rodapé nomeia o que não entrou.
- **O microfone parou de sumir da faixa** e ganhou botão que funciona — a função
  do IPC existia desde 25/07 e nunca fora ligada a widget nenhum.
- **O diagnóstico do microfone parou de dar falso positivo:** ele reprovava o
  microfone por causa do alto-falante mudo, porque o grep casava qualquer rota
  com "dualsense" no nome sem separar captura de saída.
- **O instalador passou a chamar a cura do microfone** (`doctor --fix-mic`), que
  existia e nunca era chamada.
- **O medidor do microfone por Bluetooth voltou a aparecer:** ele procurava
  fonte começando com `bluez`, e o nome publicado pelo próprio projeto é
  `hefesto_dualsense_bt_<hex>`.
- **O detector de janela pode adoecer.** A flag de saúde era um trinco de mão
  única: nenhum caminho do código a devolvia para falso, e um detector cego para
  sempre era indistinguível de um saudável. Agora ela cai e volta, o motivo da
  cegueira sobe junto, e o IPC publica a leitura crua e a idade da última
  leitura útil.
- **`IpcClient.close()` não pode mais travar a janela inteira** — o
  `wait_closed()` não tinha prazo e o executor da GUI tem um worker só.

### Adicionado

- **Aba Status reorganizada**, com os cinco defeitos que ela nomeou olhando a
  tela: microfone sempre presente com largura reservada, títulos dos analógicos
  com a mesma altura por construção, moldura por sensor, alto-falante visível e
  o vazio redistribuído. Numa segunda passada, o alto-falante desceu para junto
  do microfone, os glifos dos botões cresceram de 36 para 58 px e o card passou
  a crescer com a janela em vez de travar num número fixo.
- **Guarda de GTK real nos testes de interface.** `importorskip("gi")` aceitava
  o stub que outro arquivo de teste plantava em `sys.modules`; a guarda nova
  exige widget de verdade e torna o pulo visível. No cenário do CI, o projeto
  saiu de 24 erros de coleta e 65 falhas para zero e zero.
- **Sprints SOM-01 e JANELA-CEGA-01** documentadas — o alto-falante nunca tivera
  documento próprio neste repositório.

### Mudado

- A aba "Navegação protocolo UDP dos mods" passou a se chamar **"Navegação"**. Os modos de gatilho
  e seus parâmetros ganharam nomes em português; `start+1..8` saiu da tela.


## [0.2.0] — 2026-07-26

**Checkpoint.** Esta versão é o ponto da árvore que rodou em hardware real e foi
aprovada olhando a tela: quatro controles em co-op num jogo, numerados 1-2-3-4,
sobrevivendo a reinício do daemon. É a leva das sete queixas — sete frases ditas
em sequência, que viraram oito sprints entregues e mais quatro abertas pela
própria validação.

O tema comum das correções é sempre o mesmo, e vale escrito: **um nome para
várias coisas.** "Modo jogo" eram seis conceitos distintos; "jogador" eram cinco
números colididos em três widgets; o byte de mute do microfone tinha dois
escritores brigando; a máscara do gamepad tinha dois donos que respondiam
diferente conforme você usasse a janela ou o terminal. Nenhum desses defeitos
aparece em teste unitário — todos aparecem quando alguém usa.

**Sobre a validação:** os 5.529 testes desta versão passam, `mypy --strict` está
limpo e os quatro gates do projeto foram lidos, não suprimidos. Isso não é o
mesmo que dizer que funciona na sua mão — e o que a noite dos quatro controles
provou está separado do que ela não provou, em
`docs/research/2026-07-25-validacao-quatro-controles-e-a-numeracao-do-jogo.md`.

### Added

- **Co-op pela janela** (AUTO-01). A funcionalidade central do projeto só existia
  por linha de comando: `grep -ci coop` no arquivo da interface dava **zero**. Um
  botão "Preparar co-op (N jogadores)" encadeia modo jogo, ativação e
  renumeração. Todo o IPC já existia — era ligação, não implementação. A
  emulação de gamepad passa a nascer ligada quando há dois controles na mesa, com
  flag de recusa persistida para distinguir "nunca decidiu" de "decidiu
  desligar".
- **Número de jogador editável** (`identity.number.set`, PLAYER-01). Não existia,
  em lugar nenhum do projeto, comando que atribuísse um número a um controle — só
  o "Renumerar agora", que compacta todos e mora em outra aba. Diferente dele,
  o novo comando permuta apenas entre os controles **presentes** e não rebaixa
  quem está na gaveta.
- **Microfone com dono** (`mic.set`, MIC-USB-01), com três estados: mutar,
  desmutar e **devolver a posse** ao driver. A chave é obrigatória — omiti-la
  levanta erro em vez de virar um "desmuta" silencioso.
- **`speaker.set`**, pelo mesmo bloco de posse do report de saída. A chave só
  aparece no estado depois de uma escrita: o DualSense não devolve volume por
  report nenhum, e publicar um número antes seria inventá-lo.
- **O envelope real do protocolo UDP dos mods passa a ser aceito.** "Mods que já falam protocolo UDP dos mods funcionam
  sem adaptação" era falso: o protocolo UDP dos mods real não manda o campo `version` e serializa
  `type` como inteiro, então um pacote autêntico morria antes de qualquer
  instrução ser lida. Medido na porta 6969 do daemon vivo — antes,
  `udp.unsupported_version: 1`; depois, as seis instruções aplicadas.
- **`TriggerThreshold` implementada de verdade.** Era aceita e descartada. Não é
  efeito háptico: é corte no valor analógico entregue ao pad emulado, aplicado no
  único ponto fiel — a fronteira controle físico → gamepad virtual.
- **Modo jogo padrão** (MODO-01): quando a autoridade é de jogo e nenhum perfil
  específico opina, o modo entra **sem trocar de perfil**. O cadeado congela a
  decisão de *perfil*, não a de *modo* — essa distinção é o centro da sprint.
  Acompanha migração dos presets já instalados, porque a semeadura não
  sobrescreve arquivo existente e sem ela a cura só valeria em instalação nova.
- **Rede de segurança contra rumble preso**: teto de silêncio que zera o motor
  quando o pedido de parada se perde.
- **DKMS `hefesto-hid-playstation`**, para a contenção de canal Bluetooth quando
  dois controles pareiam com segundos de diferença, e patch do 8BitDo em modo PS4
  pelo cabo (responde 9 bytes onde o driver pede 16; dos 16 o driver usa 7).
  Ambos os interruptores nascem **desligados** — o módulo nunca muda de
  comportamento sozinho.
- **`scripts/install_fonts.sh`**: as duas fontes da identidade visual não estavam
  instaladas (0 de 797 na máquina de desenvolvimento; o `fc-match` caía em Noto
  Sans). Pacote da distro primeiro, download pinado por SHA-256 como plano B.
- **Sala limpa**: `docs/process/CLEAN-ROOM.md` com quatro regras normativas, a
  seção "O que este projeto deliberadamente NÃO incorporou" no `NOTICE`, e
  `docs/protocol/curvas-proprias.md` — que nasce vazio de propósito, porque a
  estrutura de proveniência precede o primeiro valor.
- **`docs/usage/jogos-e-mascaras.md`**, declarado fonte da verdade sobre
  compatibilidade de jogos: se outro texto do projeto divergir sobre um título, o
  outro está errado.

### Fixed

- **O jogo enxergava quatro dispositivos onde existe um controle** (JOGO-01). A
  allowlist do Steam Input desligava a deduplicação mas o gamepad virtual
  continuava de pé, então o jogo pegava um como jogador 1 e outro como jogador 2,
  e metade dos comandos ia para o controle que o jogo não lia. Agora a allowlist
  retira o vpad. Trava honesta: se a vigia que reconcilia o ambiente não puder
  ser armada, a suspensão é **abortada** com aviso — duplicado é melhor que ficar
  sem controle até reiniciar.
- **O controle sozinho na mesa nascia "jogador 2"** (NUM-01). A reserva de número
  era permanente por endereço e nada reivindicava um número vago; "Renumerar
  agora" rebaixava quem estivesse ausente — o gesto que consertava um controle
  estragava o outro. O que se persiste passa a ser **ordem de preferência**, e a
  posição exibida conta só quem está presente.
- **A escala tipográfica era código morto** (LEGIBILIDADE-01): 11 das 14 classes
  sem nenhum uso, e ~90% da tela herdava 13,33px do Pango — mexer nos degraus não
  mudaria nada na tela. Entra mecanismo de escala com dono único; dez pares de
  cor que reprovavam contraste AA foram corrigidos; o piso de área clicável
  subiu.
- **A configuração que você deixa parava de sumir** (ABAS-01 a ABAS-04). Quatro
  defeitos com uma raiz só: a aba Perfis era a única superfície que editava e
  persistia perfil sem nunca ler nem escrever o rascunho. Renomear perdia toda a
  edição da sessão sem aviso; mover o brilho um pixel limpava os ajustes por
  controle; "Parar" mentia sobre o estado parado.
- **O motor girava para sempre quando o `stop` se perdia** (RUMBLE-PRESO-01). O
  gate que ignora reports sem os bits de vibração está **certo** — sem ele, um
  report de lightbar mataria a vibração em curso. A cura não é removê-lo: é o
  teto de silêncio. A assimetria é deliberada — cortar uma vibração longa é
  aborrecimento; motor girando até a bateria acabar é desgaste de aparelho.
- **O byte de mute do microfone tinha dois escritores.** A/B no controle por
  Bluetooth: mantendo o mute a 20 Hz, nove transições em dois segundos — um
  segundo escritor desfazendo a cada ~0,44 s, a cadência exata do keepalive.
  `microphone_mute` tinha uma única ocorrência no projeto: a leitura.
- **Endereço sintetizado não é identidade.** O `usb_probe_degrade` fabrica um
  endereço a partir de (VID, PID, barramento) — zero bits do aparelho. Dois
  Nintendo-class degradados no mesmo barramento recebiam o **mesmo** endereço, e
  o segundo desaparecia calado. Endereços começando em `02` viram identidade
  volátil, e a deduplicação vira cascata.
- **O initramfs carregava o módulo velho.** O DKMS dizia "installed", o reboot
  tinha sido feito, e o 8BitDo continuava sem driver. O initramfs guardava uma
  cópia e a carregava no boot; sem os parâmetros do patch, o kernel descartava o
  `modprobe.d` **inteiro** com "unknown parameter", derrubando junto as curas que
  já funcionavam.
- **A unit do daemon nunca era instalada.** O `uninstall.sh` a removia e o
  `install.sh` nunca a instalava — quem fizesse o ciclo completo ficava sem
  daemon, sem vpad e sem gatilhos, com o instalador imprimindo o banner de
  sucesso. No mesmo commit: `./uninstall.sh --help` **desinstalava tudo**, e um
  `readonly` reatribuído encerrava o script em silêncio, fazendo perder o guard
  do Steam Input, a migração das Launch Options e o pino do Proton.
- **`led --brightness` da CLI.** Aceita 0–100 e mandava o número cru; o handler
  valida fração. `--brightness 50` era recusado e caía no fallback de hardware
  sem dizer nada; `--brightness 1` virava 100%. O teste travava exatamente o
  valor que o daemon rejeita — verde enquanto o produto não funcionava.
- **Dois gates do projeto se contradiziam.** Um exigia mascarar endereços como
  `OUI:00:00:NN`; o outro reprovava exatamente esse padrão. O desempate tinha
  sido desligar um deles, que não rodava em workflow nenhum. Um gate que ninguém
  pode satisfazer não protege nada — só ensina a ignorá-lo.
- **A hierarquia de profundidade da janela estava invertida** em relação ao
  desenho, com dois tons chapados no lugar de quatro níveis; o log da aba Sistema
  tinha fundo branco no meio do tema escuro; a aba ativa era azul, não rosa; o
  acento do sistema vazava em quatro widgets.

### Changed

- **Teto de silêncio do rumble: 6 s → 3 s**, agora por medição. Noventa minutos
  de jogo real desmentiram a premissa inicial — 17 disparos da rede de segurança,
  sete deles com valores que seriam sentidos. O teste que travava o piso em 5 s
  foi reescrito, não afrouxado: guardava um palpite, agora guarda o que a medição
  sustenta.
- **A máscara do gamepad tem dono único**, o daemon. `gamepad on` pelo terminal e
  "Jogar pelo Hefesto" pela janela entregavam máscaras **diferentes**, e a
  máscara decide se o jogo reconhece o controle.
- **Aba Status reagrupada** em três linhas, com L2/R2 e giroscópio lado a lado.
  Card de 457px para 372px contra uma faixa de 382px — o caminho de um controle
  só, o mais comum, não era aferido por teste nenhum e pedia 411px.
- **O README passou a dizer o que o projeto é.** Ele mandava clonar um
  repositório que não tem este software, e **negava uma capacidade entregue** (a
  ponte de microfone por Bluetooth, com 1.286 linhas no código). Números
  conferidos em vez de copiados. Duas páginas documentavam mecanismos que não
  existem.

### Conhecido e em aberto

Esta versão é um checkpoint honesto, não um produto fechado. O que a validação
em hardware abriu está registrado como sprint, não como promessa:

- **PLAYER-LED-01** — o número que o jogo atribui não chega ao controle físico
  nos jogadores de co-op. O mecanismo existe para o jogador 1.
- **CONTAGEM-01** — a janela exibe três contagens diferentes ao mesmo tempo
  (2, 4 e 8) com quatro controles na mesa. Cada número está certo para a pergunta
  que o próprio código faz; o erro só existe quando os três aparecem juntos.
- **IDENT-01** — o 8BitDo troca de endereço ao trocar de modo e vira dois
  controles no registro. A sprint **recusa** o palpite automático por prefixo, e
  o motivo está escrito.
- **MÁSCARA-01** — escolher, por controle, como ele aparece nos jogos.
- **MIC-BT-01** — o medidor de microfone funciona no cabo e some no Bluetooth,
  porque por rádio o DualSense não expõe placa de áudio nenhuma.
- O patch DKMS do 8BitDo em modo PS4 pelo cabo **compila e nunca foi carregado**.
- As seis sprints de sala limpa (CR-01 a CR-06) seguem abertas, e CR-02 bloqueia
  qualquer curva de gatilho própria entrar no repositório.

## [0.1.2] — RETIRADA

**Publicada em 26/07/2026 e retirada no mesmo dia. Não instale esta versão.**

A tag `v0.1.2` continua no repositório e continua apontando para os commits
originais — o histórico não foi reescrito, por decisão registrada em
`docs/process/CLEAN-ROOM.md`. O que mudou é o rótulo: esta versão não é
recomendada, e a [0.2.0](#020--2026-07-26) é o ponto que a substitui.

**Por que foi retirada.** A leva entrou de madrugada, com quinze commits e sem
nenhuma validação em hardware. Pela manhã, a janela aberta mostrou o oposto do
que fora pedido: o escopo autorizado era a faixa de baixo do card da aba Status,
e a leva mexeu na aba inteira, mandou o microfone para o rodapé quando o pedido
era colocá-lo **à direita** dos analógicos, e mudou coisas em abas que ninguém
tinha mandado tocar. Três mudanças visuais entraram **sem documento de sprint e
sem caixa de validação** — não havia como reprová-las item por item.

**O que sobrevive dela volta pela porta certa**, com caixa escrita antes do
código. A regra de método que este episódio deixou está em
`docs/process/sprints/arquivados/2026-07-26-INDICE-o-que-falta.md`: mudança que a pessoa vê
na tela não entra sem caixa escrita **antes**. Um pedido que não está escrito é
um pedido que a próxima leva vai extrapolar de novo.

Correções úteis daquela leva que **não** se perderam: a simetria do instalador
(o ciclo `uninstall`+`install` desligava seis curas de módulo em silêncio) e o
conserto do `doctor --fix-mic` seguem em `main` e voltam avaliadas, uma a uma.

## [0.1.1] — 2026-07-25

Uma leva de causas-raiz. O tema comum das correções abaixo é o mesmo: premissas
que valiam **no cabo** estavam escritas como se valessem sempre, e a interface
afirmava sucesso sem verificar.

### Added

- **"Deixar tudo pronto"** e **"Este jogo não funciona"** (aba Sistema): os dois
  botões que dispensam entender a diferença entre Steam Input e opção de
  inicialização. O primeiro fecha a Steam uma vez (com permissão), aplica tudo e
  reabre; o segundo grava o AppID do jogo na allowlist e recarrega. Os quatro
  botões antigos continuam, agora rotulados como "Avançado".
- **Fechar/reabrir a Steam com consentimento** (`with_steam_closed`): jogo aberto
  continua sendo recusa — nunca pergunta, nunca fecha.
- O **cadeado do autoswitch aparece na tela**, com o que ele implica.
- Descriminador de variante para Pro Controllers que colidem em VID:PID e serial
  (`assets/84-nintendo-pro-variant.rules`, por `bcdDevice`).

### Fixed

- **O microfone voltava mudo.** São dois estados em dois arquivos e o projeto só
  conhecia um: `default-nodes` guarda quem é a fonte padrão; `default-routes`
  guarda o *mute*, e sobrevive a tudo. Ligar o mic removia os drop-ins e o
  WirePlumber restaurava fielmente o mute salvo — sem nada no log.
- **Laço eterno a ~1 Hz no daemon.** O leitor de movimento assumia que "um
  DualSense vivo emite sempre (250-765 Hz)" — verdade no cabo, falsa em
  Bluetooth, onde o firmware emudece em repouso. Um controle parado largava o
  fd, desligava o streaming e reabria pelo broker uma vez por segundo, todo
  segundo. O teto de silêncio agora vem do barramento lido no sysfs.
- **Perfis alternando sozinhos.** Três causas: o backend X11 usava o foco real
  apenas como portão e tirava o dado do `_NET_ACTIVE_WINDOW`, que fica rançoso no
  cosmic-comp (medido: as duas fontes discordando ao vivo); um perfil catch-all
  tinha autoridade sobre a janela de um jogo; e sair de um perfil custava os
  mesmos 0,5 s de entrar. Agora o dado vem da janela do foco real, catch-all não
  entra por cima de jogo, e sair exige 12 s.
- **O modo jogo não ligava sozinho.** O cadeado do autoswitch barrava até a regra
  específica do jogo; agora ele cede para ela, e continua barrando troca por
  janela comum. A allowlist do Steam Input passa a pular só a máscara — a
  supressão do perfil não disputa nada com o jogo.
- **A interface afirmava sucesso sobre um no-op.** O botão de desligar Steam Input
  executava um modo que nunca fecha a Steam, adia em silêncio e sai com sucesso —
  e a interface toastava "Steam Input desligado" de qualquer jeito. Todo modo do
  script agora termina numa linha de resultado canônica, e o toast só diz "Pronto"
  relendo o arquivo. Os tooltips que prometiam o que o botão não fazia foram
  corrigidos.
- **`--apply`/`--restore` sem proteção de jogo aberto**, chamados direto pelo
  instalador e pelo purge: `steam -shutdown` ali mataria o jogo em andamento.
- **Numeração de controle instável entre boots.** O mapa MAC→slot era descartado
  como "sessão morta" quando o `boot_id` mudava, e cada reinício renumerava por
  ordem de conexão. A âncora agora degrada (`boot_id` → `machine-id` → nenhuma) e
  quem decide o load é a versão de schema.
- **"Os dois controles aparecem como Player 1"**: havia dois espaços de numeração
  chegando à mesma lâmpada, e um alvo fixo em 1 para o primário.
- **Padrões de player LED colidiam** acima de 4: o slot 7 acendia idêntico ao 4.
  O LED azul virou bit "+5", dando nove padrões distinguíveis.
- **Segundo Pro Controller não existia para o sistema.** Um clone que se identifica
  como Nintendo falha o handshake USB e o driver aborta o probe: sem hidraw, sem
  input, sem LEDs. O comando USB era transmitido com 2 bytes num endpoint de 64 —
  o descritor do próprio controle declara 63 bytes de dados para esse report. O
  módulo DKMS ganhou três curas opcionais (padrão = comportamento original) e um
  aviso onde antes havia silêncio.

### Changed

- A **aba Status coloca os controles lado a lado** (duas colunas): empilhados,
  dois já exigiam rolagem.
- Os **rótulos dos botões do rodapé** recebiam branco de uma regra que atingia o
  label interno, anulando a cor de cada botão — o "Aplicar" ficava branco sobre
  verde. Cada um voltou à sua cor, com o Aplicar num roxo escuro legível.
- **O CI deixou de carimbar verde sobre nada**: o passo de testes engolia a falha
  com um aviso, filtrava por markers que nunca existiram e ignorava um diretório
  inexistente. Os testes de interface pulavam calados por falta de PyGObject, e
  `tests/core` não era executado por job nenhum.

## [0.1.0] — 2026-07-24

**Primeiro lançamento público, em alfa.** A numeração recomeça em 0.1.0: as
versões 0.1.0…4.0.0 anteriores foram desenvolvimento interno, e o número novo diz
o que o software é hoje — funcional no dia a dia da mantenedora, ainda não
validado em outras máquinas. O histórico daquelas versões continua na tabela ao
fim deste arquivo.

### Added

- **Sensores na aba Status**: giroscópio (três eixos em graus/s, lidos do node de
  movimento do kernel), microfone (selo ativo/mudo e medidor de nível) e touchpad
  (posição do toque). A captura de áudio só roda com a aba visível.
- **Identidade visual nova**: logo própria, paleta Drácula com um papel por cor, e
  a interface inteira alinhada a ela.
- **"Navegação protocolo UDP dos mods"**: as abas Mouse e Teclado viraram uma só, em duas colunas.
- **Perfis manuais-only** ganham representação própria no schema, em vez de
  dependerem de um critério que nunca casa.
- **Snapshot de bond do Bluetooth na borda da conexão**, além do periódico.

### Changed

- A janela abre com a altura que o conteúdo pede: nenhuma aba precisa de barra de
  rolagem. A aba Gatilhos caiu de 606 para 180px na grade de modos, e a Emulação
  de 674 para 403px.
- A aba Perfis perdeu o bloco "Detalhes técnicos" (o JSON cru).
- README de 717 para 252 linhas; o detalhe migrou para `docs/usage/`.
- O subtítulo passa a ser "Gerenciador DualSense para Linux".

### Fixed

- **Vibração que não parava.** Efeito de duração infinita só podia ser encerrado
  pelo jogo; se ele fechasse no meio, travasse ou perdesse o comando de parada, o
  motor ficava ligado. Agora há um teto de segurança, renovado a cada novo pedido
  do jogo — vibração contínua legítima não é cortada.
- **Rumble travado sem aviso.** O botão "Parar" fixa o silêncio e nada o desfazia;
  o aviso existia só dentro da aba Rumble. Agora aparece no cabeçalho, de
  qualquer aba.
- **Um controle, dois números.** A aba Início numerava pela posição na lista
  enquanto o resto usava o identificador de sessão: a mesma janela dizia
  "Controle 1" e "Sony 3" sobre o mesmo controle.
- **Comparação de perfil sem diferenciar maiúsculas**, sem alterar o dado gravado.
- 43 cores fora da paleta, escondidas em marcação dentro do código Python.

### Known issues

- O `bluetoothd` tem um defeito de corrupção de memória, **sem correção upstream
  conhecida**, que pode derrubar os pareamentos de controles da linhagem Nintendo.
  Mitigado com snapshot na borda; ver a seção de limitações do README.
- As capturas de tela da interface ainda não foram feitas.

## [4.0.0] — 2026-07-24

Auditoria por agentes de toda a interação GUI × perfis × config por-controle,
com os 4 controles ligados (2 DualSense + Pro Controller Nintendo + 8BitDo).
65 defeitos confirmados por verificação adversarial, agrupados em 24 causas-raiz
— **todas corrigidas na raiz**. Mais a frente Bluetooth da mesma maratona.

### Added

- **"Não trocar de perfil sozinho ao abrir um jogo" (FEAT-AUTOSWITCH-LOCK-01).**
  Um cadeado na aba Início: marcado, o perfil que você deixou ativo continua
  valendo ao abrir Ficticio07, Jogo Fictício 11 ou qualquer jogo — o Hefesto não
  troca de perfil por você. Diferente do Modo Nativo (que solta o controle) e do
  pause (que para tudo): aqui só a decisão de perfil congela; gamepad, co-op e
  rumble seguem. Persiste entre reinícios.
- **Editor simples ganhou "Jogo da Steam" (R-12).** Dá para criar um perfil que
  casa por AppID da Steam (`steam_app_<id>`) sem entrar no modo avançado — e ele
  já sugere o AppID do jogo em foco. Perfis sem regra alcançável passam a mostrar
  "Só manual (nunca ativa sozinho)" na coluna "Quando usar".

### Fixed

- **A config que você deixa passa a ser respeitada ao abrir o jogo.** Era a
  queixa central. O rascunho da GUI só carregava no boot, então após o autoswitch
  trocar de perfil as abas editavam e salvavam o perfil ERRADO; "Salvar" na aba
  Perfis descartava o que as outras abas ajustaram; o rodapé reemitia a regra do
  perfil errado; e um perfil catch-all (`vitoria`) era tratado como "o perfil do
  jogo" ao abrir o Jogo Fictício 11, apagando seus ajustes. (R-01, R-02, R-08,
  R-09, R-11.) O perfil do Ficticio07 agora aplica o MODO mas respeita cor/gatilho/
  rumble que você travou na mão (PERFIL-MANUAL-VENCE-01).
- **Edição controle-a-controle volta a funcionar.** O alvo de edição seguia a
  CONTAGEM de controles, não o seu gesto — com um único DualSense no kernel, a
  edição por-controle ficava desligada sem aviso, e a queda de um controle
  apagava o override dos outros. Agora segue o gesto. "Apagar" da Lightbar passou
  a mirar o controle certo, e "Aplicar" deixou de dizer "aplicado" quando não
  aplicou nada. (R-16, R-17, R-18.)
- **Player LEDs 1-2-3-4 sem duplicar.** Duas autoridades escreviam o mesmo LED
  com números diferentes; a saída do backend foi reorganizada em camadas com dono
  (jogo > co-op > seu override > automático > padrão), o co-op parou de brigar
  com o reasserto periódico, e a numeração dos externos parou de colidir com a do
  co-op. (R-13, R-14, R-15, R-20.)
- **O modo do perfil deixa de ser descartado em silêncio.** Mexer na máscara e
  abrir o jogo em menos de 30 s não perde mais o modo do perfil (ele é reaplicado
  quando o lock manual expira); o perfil não desliga mais o vpad no meio da
  partida; e a máscara que você escolheu para de ser reescrita no disco pelo
  perfil do jogo. (R-03, R-05, R-07.)
- **O botão "Desligar" dos gatilhos LIBERA a trava** em vez de re-armá-la — antes
  o botão de "voltar ao normal" pausava a troca automática sem avisar. (R-19.)
- **Renomear perfil não apaga mais outro sem querer.** A identidade do arquivo é
  o slug: salvar "Navegacao" deixou de sobrescrever "Navegação" em silêncio, e o
  rename migra de verdade. (R-10.)
- **Sem travadas de segundos durante o jogo.** A leitura de calibração do co-op
  saiu da thread do laço de input — não congela mais os 4 jogadores por segundos.
  (R-22.)

### Fixed — Bluetooth

- **8BitDo por Bluetooth voltou a conectar (BT-SNIFF-PER-OUI-01).** O modo ativo
  "sem sniff" que estabiliza o Pro Controller genuíno estava sendo aplicado ao
  ADAPTADOR inteiro e quebrava a conexão do 8BitDo (clone) — regressão medida por
  A/B ao vivo. Agora o "sem sniff" é aplicado só ao Pro Controller genuíno; o
  8BitDo pega o sniff que precisa para conectar. (Por BT ele conecta mas ainda
  cai sob carga — o cabo segue sendo a via confiável.)
- **Controle "Conectado" mas sem responder curado (SDP-CACHE-01).** Um DualSense
  podia aparecer conectado no sistema e não gerar controle nenhum, por causa de
  um registro de serviço Bluetooth truncado. O snapshot de bonds passou a
  preservar esse registro, o watchdog aprende a recuperá-lo, e o doctor distingue
  "só a direção da conexão" (curável) de "o controle travou" (reset de hardware).
- **O uninstall volta a desfazer o modo ativo Bluetooth.** O comando de reversão
  usava a sintaxe errada (`hciconfig lp` exige vírgula, não espaço) e virava um
  no-op silencioso — quem desinstalava ficava com o adaptador alterado.
- **Watchdog Bluetooth: o `Trusted` deixa de depender de conexão
  (WATCHDOG-TRUST-DEADLOCK-01).** Um controle sem trust é recusado ao reconectar,
  e sem reconectar o watchdog nunca o alcançava — um deadlock. Agora o trust é
  reaplicado a todo controle com bond, conectado ou não.

### Added

- **Controles externos no seletor do topo (8BIT-02).** Os controles que NÃO são
  DualSense (8BitDo/Nintendo em modo Switch, Xbox, etc.) agora aparecem como
  botões no seletor do topo (ao lado de "Todos | 1·BT | 2·BT"), com rótulo
  amigável ("Nintendo · cabo"). Clicar num deles abre uma ficha secreta
  read-only SÓ daquele controle — tipo, como conectou, driver do Linux — deixando
  claro que **ele funciona (pelo Linux + Steam) e o Hefesto não mexe nele**
  (nada de cor/gatilho/co-op virtual: exclusivo do DualSense). Quando é um
  controle em modo Switch por Bluetooth, a ficha avisa que ele pode travar
  sozinho — é o driver `hid-nintendo` do kernel desistindo, não o Hefesto, e a
  saída estável é o cabo. Escopo enxuto de propósito ("só ver como aparecem, não
  uma super central"): superfície 100% read-only, sem o Hefesto adotá-los.
- **Numeração de co-op sincronizada entre a GUI e o LED do controle externo
  (8BIT-02).** No co-op MISTO (DualSense + Nintendo/8BitDo), o daemon continua a
  contagem dos DualSense nos externos — com 2 DualSense (jogadores 1 e 2), o 1º
  externo é o **3** e o 2º é o **4** — e ESCREVE esse número no LED de player do
  próprio controle (os LEDs verdes do modo Switch), para o número da interface
  bater com o LED físico. Só LED, nunca input. A nova regra udev
  `79-external-controller-leds` (instalada por padrão, `< 73` não se aplica: LED
  é inócuo) torna esses nós graváveis pelo daemon sem root; sem ela a escrita
  falha em silêncio e o número cai no default do kernel, sem regressão de input.
- **Orientação de "como o jogo enxerga" o controle Nintendo/8BitDo (8BIT-02).**
  A ficha do controle mostra o modo atual (Nintendo/Switch ou Xbox/X-input) e
  explica, sem jargão, a troca de HARDWARE (combo ao ligar): o modo **Xbox
  (X-input)** é a raiz da estabilidade — o jogo vê um Xbox 360 de verdade (driver
  `xpad`) e foge do driver que morre em Bluetooth; o modo **Switch** dá
  giroscópio mas trava por BT. É orientação honesta, não uma promessa de cura.

## [3.14.0] — 2026-07-17

### Fixed

- **A cor automática por controle agora aparece sozinha no boot e ao acordar o
  controle (COR-WAKE-01).** Ela só surgia depois de uma ativação manual de
  perfil; com os DualSense dormindo em Bluetooth no boot (ou num resume que
  reseta o LED da classe do kernel), os dois ficavam no MESMO azul-fraco padrão.
  O daemon passa a reconciliar a cor resolvida por-controle em TODA
  reconexão/hotplug (validado ao vivo: azul no 1, vermelho no 2, sozinhos).
- **Salvar um perfil de programa específico como "Sempre" agora pede
  confirmação (COR-A).** Desligar o "Modo avançado" e Salvar convertia o alvo
  (janela/processo) em "Sempre" em silêncio — o perfil que valia só num jogo
  passava a valer para tudo, com o toast dizendo "Perfil salvo".
- **Aba Teclado inteira em português de gente (KBD-01).** Os tokens crus do
  kernel (`KEY_LEFTALT`, `__OPEN_OSK__`, ids `l1`/`create`) viraram nomes
  reconhecíveis ("Alt + Tab", "Abrir teclado na tela", "L1"), com a edição
  convertida de amigável para cru na fronteira.
- **Jargão que vazava para quem usa, em toda a GUI.** "daemon offline?" virou
  "ligue na aba Sistema"; a aba Rumble parou de mandar clicar um botão
  inexistente ("Devolver ao jogo"); a aba Emulação mostra "9 controles
  detectados pelo sistema" no lugar dos caminhos crus `/dev/input/js*`; toasts
  pararam de despejar tuplas RGB, exceções Python cruas e comandos de terminal
  (`pip`, `modprobe`, `install_udev.sh`, "storm -71"); "Daemon" virou "Hefesto"
  na aba Status; a prévia da Lightbar mostra a cor REAL do controle (não a
  manual) quando o automático está ligado.
- **README**: o passo de desduplicação parou de mandar colar a variável
  `SDL_GAMECONTROLLER_IGNORE_DEVICES` na Steam — o wrapper `hefesto-launch`
  (instalado por padrão) cuida disso; o botão vira só o último recurso manual.
- **Numeração de controle consistente** entre os cards, o seletor de alvo e o
  applet: tudo pelo número de SESSÃO do controle (`player_slot`), nunca pela
  posição na lista — o mesmo controle deixou de aparecer como "1" num lugar e
  "2" noutro.

Base da auditoria: `docs/process/sprints/2026-07-17-AUDITORIA-onda-validacao-e-correcoes.md`
(28 agentes, verificação adversarial; 6 HIGH + o batch de jargão corrigidos).

### Added

- **Cores automáticas por controle (COR-01/COR-03), estilo PS5.** Cada DualSense
  conectado ganha sozinho uma cor de lightbar (1=azul, 2=vermelho, 3=verde,
  4=rosa, 5+=branco) e o player-LED com o **número do controle**, pela ordem de
  conexão da sessão — replug recupera o mesmo número; sessão nova renumera do 1.
  A precedência é POR CAMPO: cor explícita por-controle > automática > global do
  perfil (o co-op, quando ativo, continua vencendo por cima). Toggle "Cores
  automáticas por controle" na aba Lightbar (`leds.auto_player_colors`, ligado
  por padrão) + botões "Voltar (todos) ao automático".
- **Aba Status em cards por controle (STATUS-01/02/03 + BT-03).** Um card por
  DualSense com swatch da cor real do lightbar, bateria própria, inputs ao vivo
  (sticks/gatilhos/botões) **tintados na cor do próprio controle** com
  contraste garantido ≥ 3.0 (matiz preservado; cor escura é clareada — o
  swatch mostra a cor crua), rótulo honesto da fonte da cor ("apagada" só
  quando fomos nós que apagamos; "cor desconhecida" quando não dá para saber)
  e aviso de emulação degradada por controle (backend uinput + motivo).
- **Lembrete do wrapper 1x por jogo (DEDUP-05).** Com a emulação ativa e um
  jogo Steam em foco que ainda não abre pelo `hefesto-launch`, a GUI mostra UM
  diálogo (nunca popover) com a linha para copiar; "Não perguntar para este
  jogo" persiste a dispensa. Sem o wrapper o pior caso é controle DUPLICADO —
  nunca zero controles.
- **doctor.sh**: as 7 regras udev canônicas (70/71-uhid/71-uinput/72/76/77/78)
  agora são conferidas (antes 4; a 75 de áudio segue opt-in); probe read-only
  da gravabilidade do nó de LED (a rota da cor por-controle em BT); e o
  diagnóstico da cascata de morte do 8BitDo/hid-nintendo por Bluetooth
  (informativo, zero falso-positivo — a linha isolada não dispara).
- **Inventário read-only de gamepads externos** no IPC `controller.list`
  (opt-in): nome, VID:PID, barramento, driver do kernel — o 8BitDo e afins
  aparecem com identidade honesta, sem o hefesto adotá-los.
- **Guia**: `docs/usage/troubleshooting-8bitdo.md` — modos do SN30 Pro, o que
  cada um expõe, a assinatura de morte por BT e os comandos de diagnóstico.

### Changed

- **Mudança visível ao atualizar**: perfis existentes com cor global salva
  passam a exibir **cores automáticas por controle** (o novo
  `auto_player_colors` nasce ligado — é o comportamento pedido, mas muda o que
  se vê sem ação da usuária). Reaplicar uma cor manualmente (por controle ou
  em "Todos", que desliga o automático com aviso) volta a valer como antes.
- **Downgrade quebra para perfis re-salvos**: `LedsConfig` é `extra="forbid"` —
  qualquer perfil salvo pela versão nova (ganha `auto_player_colors`; e
  `controllers` quando usado) fica inválido em daemon antigo (warning
  `profile_invalid`, some da lista). Aceito porque daemon+GUI shippam juntos.
- **O player-LED fora do co-op mostra o número do CONTROLE (slot de sessão),
  não o número de jogador que o jogo atribui** — os dois podem divergir em
  borda de replug do primário (jogos numeram pela ordem de enumeração do SDL).
  Com o co-op ativo, o LED volta a mostrar o número de JOGADOR do co-op.
- **Perfis por controle (PERFIL-06): revert do co-op resolve POR CONTROLE +
  contrato de downgrade.** Desligar o co-op (ou um jogador sair) devolve cada
  controle ao padrão de player-LED RESOLVIDO para ele — o override do mapa
  `controllers` do perfil onde existe, o padrão global onde não — em vez de
  re-emitir o broadcast global por cima do override; o caminho novo também
  deixou de apagar os overrides por-uniq registrados no backend (o revert
  antigo, por `set_player_leds` broadcast, limpava o campo de todos).
  **Downgrade**: como a serialização OMITE o campo `controllers` quando
  ausente/vazio (PERFIL-02), só perfis que USAM `controllers` são rejeitados
  por um binário antigo (`extra="forbid"` → warning `profile_invalid`, o
  perfil some da lista até o campo ser removido do JSON) — aceito porque
  daemon+GUI shippam juntos. Sem a omissão, TODO perfil salvo pelo binário
  novo seria rejeitado no downgrade — por isso ela é requisito de
  compatibilidade, não estética.

## [3.13.3] — 2026-07-14

Três percalços do instalador flagrados num ciclo `./uninstall.sh` seguido de
`./install.sh` rodado não-interativo.

### Fixed

- **`install.sh` agora cacheia a credencial `sudo` UMA vez no início**
  (BUG-INSTALL-SUDO-NONINTERACTIVE-01). Vários sub-passos usam `sudo`
  internamente (regras udev, cura persistente do storm via
  `install_snd_quirk.sh`, e o `just install` do applet COSMIC). Sem cachear a
  credencial, cada um tentava pedir a senha por conta própria e, sem TTY
  (install rodado não-interativo), FALHAVA — e o passo seguia como se tivesse
  dado certo: o `/etc/modprobe.d/hefesto-dualsense-storm.conf` não era gravado
  (a cura runtime pegava, a persistente sumia no reboot) e o applet abortava com
  "Recipe `install` failed". Agora o install prima a credencial no começo
  (uma senha), mantém viva durante a build longa do applet (>10 min) e o step da
  cura tem post-check explícito: se o `.conf` não existir ao final, AVISA em vez
  de fingir sucesso.
- **Applet COSMIC passa a ser instalado por padrão** em sessões COSMIC
  (BUG-INSTALL-APPLET-OPT-IN-SKIPPED-01). Antes era opt-in
  (`--enable-cosmic-applet`), então um `./install.sh` comum PULAVA o applet — e
  quem já o tinha o perdia num ciclo desinstala+reinstala. Agora instala quando
  faz sentido (em COSMIC, ou se já está instalado, ou se forçado pela flag), com
  opt-out via `--no-cosmic-applet`. A build exige `cargo`+`just`; se ausentes, o
  install NÃO falha — só avisa como instalar o Rust.
- **`uninstall.sh` também cacheia o `sudo` uma vez no início**
  (BUG-UNINSTALL-SUDO-NONINTERACTIVE-01), simétrico ao install. Sem isso, num
  ciclo não-interativo o bloco de udev abortava com "sudo recusado/sem TTY" e o
  `sudo rm` do applet era mascarado por `|| true` — a cura `.conf` e o binário do
  applet sobreviviam ao wipe. Agora a credencial é primada e mantida viva, então
  a desinstalação remove tudo de fato.
- **Detecção de "Steam rodando" não confunde mais com o `earlyoom`**
  (BUG-STEAM-DETECT-EARLYOOM-FALSE-POSITIVE-01). O `disable_steam_input.sh` casava
  o `steamwebhelper` pela cmdline inteira (`pgrep -f`), então o `earlyoom` — que
  lista `steam|steamwebhelper` no seu regex `--avoid` — dava falso-positivo: o
  desligar do Steam Input travava com "Steam ainda rodando" e o `pkill -f` de
  fallback chegava a mirar o próprio `earlyoom`. Agora o `steamwebhelper` é casado
  por nome EXATO de processo (`pgrep -x`/`pkill -x`).

### Changed

- **O `venv` do formato nativo já vem com o extra `[dev]`** (ruff/mypy/pytest)
  por PADRÃO (BUG-INSTALL-VENV-NO-DEV-01). Antes o `install.sh` recriava o
  `venv` só com o essencial, e o gate pré-release (`ruff`, `mypy`) não rodava
  local sem um `pip install -e ".[dev]"` manual. Nova flag `--no-dev` pula os
  dev tools para CI/máquina enxuta. Se a instalação com `[dev]` falhar (ex.:
  offline), cai para só o essencial e avisa, em vez de abortar o install.

## [3.13.2] — 2026-07-14

### Removed

- **Launcher standalone "DualSense Fix (udp)" e o `dualsense_fix.sh`** — eram baseados na
  teoria de hardware (I/O die / power) que foi REFUTADA; a causa do storm é o
  áudio USB e a cura de raiz (quirk do `snd_usb_audio`) já está integrada e
  instalada por padrão. Removidos: o `.desktop` do menu, o `dualsense_fix.sh`, o
  empacotamento no `.deb`, o botão "Reaplicar tudo (terminal)" da GUI e a flag
  `doctor --reapply-all` (que o invocava). O que fica: o cartão anti-storm
  ("Reaplicar fixes seguros" + cura de raiz) e o watcher de auto-recuperação
  `hefesto-usb-recover` (coisa separada). O `uninstall.sh` limpa o launcher
  residual.

### Fixed

- **Applet COSMIC: marca visual do item ativo** — o modo/máscara selecionado no
  popover não recebia marcador (eram dois espaços iguais, glifo comido numa
  edição). Agora o ativo mostra "> " e o co-op um "[x]/[ ]".

## [3.13.1] — 2026-07-14

Correções da auditoria pré-release (bugs de UI e paridade de empacotamento) que
não bloqueavam o rumble/storm, mas quebravam fluxos secundários ou pacotes.

### Fixed

- **Trocar a máscara não congela mais o input** (M4): o teardown dos controles de
  co-op fechava o fd só depois de um `join` de 2s por jogador (a thread ficava
  parada em `select()`); trocar dualsensexbox travava o P1 por 2-6s. Agora o fd
  é fechado na hora, desbloqueando a leitura.
- **Botão PS volta a abrir a Steam no desktop** (M5): o botão PS era suprimido
  pela mera existência do gamepad virtual, matando "abrir a Steam" no desktop com
  a Steam fechada. Agora só é suprimido quando a Steam já está rodando (em jogo).
- **Aba Rumble: o teste de 500 ms é cancelável** (M6): clicar Parar/Aplicar/
  Devolver dentro da janela do teste não é mais desfeito pelo timer pendente.
- **Cartão anti-storm reavaliado ao abrir a aba e no "Atualizar"** (M7): o
  diagnóstico não fica mais preso ao estado do bootstrap.
- **"Reaplicar tudo (terminal)" abre mesmo sem o `.desktop`** (M8): confere o
  código de saída do `gtk-launch` e cai num emulador de terminal.
- **"Reaplicar fixes seguros" dá retorno final** (M9): a barra não fica mais em
  "Reaplicando..." para sempre.
- **Empacotamento**: os scripts que a GUI/doctor executam vão no `.deb` (M10); a
  cura de raiz é empacotada no path VIVO `/usr/lib/modprobe.d` também no `.deb` e
  no PKGBUILD (M11/M13); o PKGBUILD usa o conjunto canônico de regras udev (sem
  as 73/74 que alimentavam o storm) e as units systemd corrigidas (M13/M14).

### Added

- **Indicador de estado da vibração na aba Rumble** (Feature #4): mostra se a
  vibração está "com o jogo" ou "fixa" e quantas vezes o jogo pediu vibração
  (`rumble_ff`) — antes essa observabilidade não tinha consumidor.

### Changed

- O gate de versão (`check_version_consistency.py`) agora cobre PKGBUILD, spec,
  nix e debian/control (M12) — Arch/Fedora/Nix estavam presos em 3.4.0, agora
  todos em sincronia. O gate de paridade cobre `assets/modprobe/*.conf` (M11).

## [3.13.0] — 2026-07-14

### Added

- **Cura de raiz do travamento do USB (storm -71)** — instalada **por padrão**. O
  storm foi provado como o `snd-usb-audio` sondando o mixer UAC do DualSense e
  saturando o canal de controle (EP0) a cada re-enumeração, colidindo com o
  `usbhid` (`can't add hid device: -71`) num laço de desconexão. O ajuste
  (`quirk_flags=054c:0ce6:ignore_ctl_error|ctl_msg_delay_1m`, em
  `/etc/modprobe.d/hefesto-dualsense-storm.conf`) torna a sondagem tolerante e
  espaçada — **preservando o microfone e o fone do controle**, ao contrário da
  regra 75 (áudio-off), que segue opt-in. Validado em gameplay: storm ZERO numa
  sessão que antes derrubava o controle em minutos. `scripts/install_snd_quirk.sh`
  (`--status`/`--remove`/`--runtime`); step 3c do `install.sh` (`--no-snd-quirk`
  pula); remoção simétrica no `uninstall.sh`.
- **Vibração dos jogos de ponta a ponta no modo "Jogar pelo Hefesto"** — com a
  máscara **Xbox 360**. Causa-raiz provada: com a máscara DualSense o SDL/HIDAPI
  do jogo adota o controle **físico** via `/dev/hidraw` e **ignora** o gamepad
  virtual (mesmo VID/PID, sem hidraw) — o force-feedback nunca chegava ao nosso
  pipeline. Perfis de jogo migrados para `xbox`.
- **Botão "Copiar opções p/ jogos"** (aba Daemon → cartão Anti-storm): copia as
  Opções de Inicialização da Steam que acabam com o **controle duplicado** no jogo
  (`SDL_JOYSTICK_HIDAPI=0 SDL_GAMECONTROLLER_IGNORE_DEVICES=0x054c/0x0ce6 %command%`)
  mantendo a vibração.
- **Diagnóstico da cura no doctor/GUI**: `check_snd_quirk` (a cura está ativa?) e
  `check_snd_audio_healthy` (mic+fone do controle presentes?).
- **Contador de force-feedback por gamepad virtual** no `daemon.state_full`
  (`rumble_ff.plays`) + estado `rumble_passthrough`/`rumble_active` — dá para ver
  se o jogo está mesmo pedindo vibração.

### Fixed

- **Perfil devolve a vibração ao jogo** (`rumble.passthrough`): testar os motores
  na GUI fixava o rumble e o perfil do jogo **não soltava** — o force-feedback do
  jogo era ignorado mesmo com a máscara certa. Agora ativar um perfil com
  `passthrough` (o padrão) libera o rumble fixado.
- **Máscara propaga aos controles de co-op**: trocar dualsensexbox recriava só o
  gamepad do P1; os jogadores 2+ ficavam na máscara antiga (vibração morta e
  prompts divergentes).
- **Co-op não duplica o input no boot**: com o MAC do primário ainda não resolvido
  (~5 s), o co-op criava um jogador secundário para o **próprio** controle do P1.
- **Modo Nativo não pisa mais nos LEDs do jogo**: a rota sysfs de lightbar/
  player-LED ignorava o mute de output; agora respeita e re-aplica o perfil ao sair.
- **Botão PS não rouba mais o foco para a Steam** durante o jogo (com o gamepad
  virtual ativo, o PS já vai cru para o jogo).
- **Cursor não salta ao sair do Modo Nativo**: o movimento do touchpad acumulado
  enquanto o input está congelado agora é descartado.
- **Aba Rumble**: terminar o teste dos motores devolve a vibração ao jogo (antes
  deixava o rumble travado em silêncio); os botões explicam o que fazem.

### Docs

- README: seção **"Jogar sem travar"** (travamento do USB, vibração e controle
  duplicado — a receita completa) e **"Limitações por modo"** (o que só o Modo
  Nativo entrega — gatilhos adaptativos, giroscópio, touchpad — e por quê).
- Auditoria da matriz capacidade × modo e o design/plano anti-storm em
  `docs/process/sprints/2026-07-14-*`.

## [3.12.0] — 2026-07-13

### Added

- **Multi-controle de verdade (até 4 jogadores locais)**: identidade de
  controle por MAC de ponta a ponta (backend hidapi, evdev e co-op falam a
  mesma língua — FEAT-DS-CONTROLLER-IDENTITY-01), acabando com a duplicação
  de input ao plugar um 3º controle; co-op local cria um gamepad virtual POR
  jogador sem cap de jogadores; **cada controle mostra o player LED do seu
  jogador** (P1..P4, via sysfs por MAC — FEAT-COOP-PLAYER-LED-01), com
  presets Player 3/Player 4 novos na aba Lightbar.
- **Co-op é o padrão** (FEAT-COOP-DEFAULT-ON-01): com 2+ controles em modo
  jogo, "cada controle = um jogador" já vem ligado; o que se persiste é o
  opt-out. Voltar ao desktop não apaga a preferência.
- **Modo por perfil** (FEAT-PROFILE-MODE-01): perfis ganham a seção `mode`
  (`desktop` | `gamepad` + máscara + co-op | `native`) com lock manual de
  30 s e reversão ao trocar para perfil "sem opinião". Presets novos:
  `ficticio07_nativo` (Jogo direto/Sony ao focar o jogo) e `coop_local`.
  Editor de Perfis da GUI ganhou o seletor de modo.
- **Política de rumble por perfil** (FEAT-RUMBLE-POLICY-PROFILE-01):
  `rumble.policy`/`custom_mult` persistem no perfil, com applier próprio
  (mesma semântica de lock/reversão do modo) — "Salvar Perfil" não descarta
  mais a política.
- **Aba Início** (FEAT-GUI-HOME-TAB-01): primeira aba com o comutador
  "O que o controle faz agora" (Controlar o PC / Jogar pelo Hefesto / Jogar
  direto (Sony)), co-op, máscara, um card por controle (transporte, bateria,
  fim do MAC) e "Desligar Hefesto (voltar ao Linux puro)" que NÃO religa
  sozinho ao reabrir a GUI.
- **Applet COSMIC com os modos** : seção "O que o controle faz" no popover
  (3 modos + cada-controle-é-um-jogador + máscara DualSense/Xbox), linha de
  modo no status com origem "(pelo perfil)".
- **Hotplug rápido no backend** (FEAT-BACKEND-HOTPLUG-FAST-01): controle
  plugado com o daemon vivo entra em ~2 s (watch de /dev/input barato no
  reconnect_loop; fallback de 30 s mantido).
- **Diagnóstico do detector de janela** (FEAT-WINDOW-DETECT-DIAG-01):
  `state_full` expõe `window_detect_backend/healthy/last_class` (dá para
  capturar o wm_class de um jogo sem journal) e o `doctor.sh` ganhou a seção
  "detector de janela" com veredito OK/DEGRADADO/CEGO (no COSMIC/Wayland
  nativo: DEGRADADO — jogos XWayland/Proton seguem detectáveis via Xlib).
- **Semeadura runtime dos presets** (FIX-PACKAGING-SEED-PARITY-01): a
  primeira carga de perfis semeia os presets default (copy-if-absent com
  marker compartilhado com o install_profiles.sh) — usuários de `.deb`/
  AppImage passam a receber os perfis novos sem passo manual.
- Regra udev 78: Motion Sensors do DualSense deixam de enumerar como
  joystick (jogos param de ver 3 "joysticks" por controle).

### Changed

- Performance multi-controle: varredura de /dev/input saiu do caminho quente
  (InputDirWatch), forward analógico só emite eixo que mudou, `os.nice(5)`
  (env `HEFESTO_DUALSENSE4UNIX_NICE`), throttle do report HID adaptativo ao
  nº de controles (cap 32 ms) e write OUT com dirty-flag + keepalive 0,5 s.
- `state_full.controllers` agora traz `uniq` (MAC) e `battery_pct` por
  controle.
- Terminologia dos modos sem jargão (UX-MODE-TERMS-01): "Desktop/Jogo
  (gamepad virtual)/Jogo nativo" viraram "Controlar o PC / Jogar pelo
  Hefesto / Jogar direto (Sony)" na GUI e no applet.
- `check_packaging_parity.sh` passou a validar a paridade de TODAS as regras
  udev nos instaladores; a lista de regras do `install.sh` é derivada dos
  assets (não desatualiza mais).

### Fixed

- **Vibração dos jogos no DualSense — 3 causas encadeadas, flagradas em
  gameplay ao vivo (Ficticio07)**: (1) o gamepad virtual NÃO anunciava
  force-feedback (a lib python-uinput não suporta FF) — vpad migrado para
  python-evdev com FF_RUMBLE/FF_PERIODIC completos; o rumble do jogo agora
  passa pelo gerenciador do Hefesto (política + intensidade global) e chega
  ao controle físico do jogador certo, inclusive no co-op
  (FEAT-VPAD-FF-PASSTHROUGH-01); (2) no Modo Nativo, o keepalive do
  report_thread pisoteava o rumble/gatilhos/LED que o jogo escrevia no hidraw
  a cada 0,5 s — em nativo o output HID do Hefesto agora é 100% mutado
  (FEAT-NATIVE-OUTPUT-MUTE-01); (3) sair do jogo revertia o nativo-de-perfil
  sem devolver o gamepad/co-op de antes (a usuária ficava sem controle —
  BUG-NATIVE-REVERT-DROPS-STASH-01). Nota: haptics por ÁUDIO (Ficticio07 & cia)
  seguem indisponíveis por decisão (o áudio do DualSense fica suprimido pelo
  anti-storm); o caminho garantido de vibração é "Jogar pelo Hefesto".
- Comutador de modo e máscara da aba Início não disparavam nada (assinatura
  errada do handler do sinal `changed` — BUG-HOME-SEGMENTED-SIGNATURE-01).
- "Salvar Perfil" do rodapé zerava o `match` (virava "any"), apagava a seção
  `mode`/`suppress` e resetava a prioridade do perfil ativo
  (BUG-FOOTER-SAVE-DROPS-SECTIONS-01); renomear pelo campo Nome criava perfil
  com config default em vez de levar a config do selecionado
  (BUG-RENAME-DROPS-CONFIG-01).
- Trocar de modo na Início mostrava "Falha" com o modo já aplicado (timeout
  IPC de 0,25 s curto demais para criar uinput+grab — agora 2 s); "Desligar
  Hefesto" dava toast de sucesso mesmo com o systemctl falhando; render
  offline deixava descrição/origem/máscara do último estado online.
- Lista de Perfis não re-marcava o ativo quando o autoswitch/hotkey trocava o
  perfil; aba Daemon não re-renderizava ao ser exibida; poller de 10 Hz da
  Status rodava com a aba invisível; cartão UINPUT da Emulação ficava stale
  com o daemon offline.
- Botão "Personalizar" duplicado nos presets por posição dos Gatilhos;
  ajustes de slider/preset de gatilho e a política de rumble exibida agora
  entram/derivam do draft (o que a tela mostra é o que "Salvar Perfil"
  grava); slider de intensidade custom passou a cobrir até 200%.
- Flatpak: o manifesto só embalava 3 das 6 regras udev obrigatórias e o
  `install-host-udev.sh` abortava — setup de udev do Flatpak não instalava
  NADA (FIX-FLATPAK-UDEV-PARITY-01; parity check agora cobre o manifesto).
  AppImage passa a bundlar os presets default (semeadura runtime resolve via
  `sys.prefix`). `dev_bootstrap.sh` criava venv sem `--system-site-packages`
  (GUI sem PyGObject em bootstrap dev fresco).
- Interface "balançava" ao passar o mouse nos botões: hover mudava a
  espessura da borda (1px→2px), o layout renegociava e oscilava em loop —
  ênfase de hover agora é só cor (BUG-GUI-HOVER-JITTER-01).
- Seletor de máscara cortado na borda direita na aba Início e no editor de
  Perfis (BUG-HOME-MASK-CLIP-01) — máscara em linha própria; cards de
  controle com tamanho uniforme.
- Co-op não cria mais gamepad virtual com grab apenas "pendente" — só com
  EVIOCGRAB confirmado (BUG-COOP-GRAB-PENDING-VPAD-01); fim da janela de
  input dobrado no hotplug.
- `Icon=` do `.desktop` do applet apontava para nome de ícone inexistente.

## [3.11.0] — 2026-07-09

### Added

- **Modo Nativo — "release total" do controle** (FEAT-NATIVE-MODE-01): um botão
  de parar que de fato solta o DualSense para o jogo usar os gatilhos adaptativos
  NATIVOS da Sony (Ficticio07 & cia), sem o hefesto no meio. `hefesto-dualsense4unix
  native on|off|status` (CLI) + `native.mode.set` (IPC). Ligado: gatilhos Off/Off
  (o jogo impõe os seus), rumble em passthrough, emulação de mouse/gamepad off
  (libera o grab), autoswitch/hotkey de perfil travados e o dispatch de input
  congelado (gate pelo próprio flag, não por pause — `daemon.resume` não
  des-solta). O estado da emulação (mouse/gamepad) é guardado e RESTAURADO ao
  desligar; sobrevive a reboot.
- **Modo point-and-click por perfil** (FEAT-POINT-AND-CLICK-01): perfil ganha
  seção `mouse` opcional (`enabled/speed/scroll_speed`); ao focar o jogo (ex.:
  Grim Fandango), o autoswitch liga o modo mouse com a velocidade do perfil,
  respeitando um lock manual de 30 s (não mata um gamepad virtual ligado na mão).
  Preset default `point_and_click` + supressão de bindings de desktop no jogo.
- **Diagnóstico anti-storm unificado no `doctor`** (FEAT-DS-UNIFY-01): o
  DualSense Fix (udp) foi trazido para dentro do hefesto na parte segura —
  `doctor` mostra o bloco "anti-storm / sistema" (quirk, Steam Input, WirePlumber,
  regra áudio-off, tudo read-only); `doctor --fix-safe` aplica o seguro sem sudo
  (Steam Input OFF + WirePlumber); `doctor --reapply-all` invoca o `dualsense_fix.sh`
  (privilegiado, pede senha). Cartão equivalente na aba Daemon da GUI. A fronteira
  Aurora é respeitada (kernel cmdline + regras 99-usb continuam dela).

### Changed

- **Cursor do modo mouse reescrito** (FEAT-MOUSE-CURSOR-FEEL-01): pipeline float
  com deadzone radial reescalada, curva expo e carry sub-pixel no stick (todas as
  velocidades passam a funcionar; simétrico; sem degrau). Velocidade persiste
  entre restarts. Aba Mouse sincroniza com o estado vivo do daemon e o "Aplicar"
  não desliga mais uma emulação ligada por fora (BUG-MOUSE-GUI-SYNC-01).
- **Últimos dropdowns viram botões segmentados**: os combos de PRESET de gatilho
  (imunes ao bug de foco do cosmic-comp) — completando a migração dos combos.

### Fixed

- **GUI "botões que aumentam e diminuem"**: os labels de posição do stick tinham
  largura variável (o número muda de dígitos) → re-layout do painel a 10 Hz.
  Campo de largura fixa (monospace) elimina o reflow.
- **`point_and_click` não instalava em upgrade** e vários bugs de emulação
  (gamepad morto ao ativar o perfil, flags invertidos no boot, seção mouse
  descartada ao salvar o perfil, race de device uinput) — achados e corrigidos
  por três rodadas de auditoria adversarial.
- **Remediação de estabilidade da GUI no COSMIC** (GUI-ESTABILIDADE-COSMIC-
  REMEDIATION-01): 19 achados de 4 auditorias + reprodução ao vivo, corrigidos em
  5 workstreams. **Rodapé** voltou a `GtkBox` (o `GtkFlowBox` dropava 3 de 4 botões
  / `Negative content width`). **Janela preta no boot** (race de primeiro-frame
  XWayland+NVIDIA): monta os widgets antes do `show_all` + repaint forçado pós-map.
  **Rumble** com exclusão mútua real (1 política afundada por vez; clique sempre
  reenvia IPC). **Teclado** parou de apagar os bindings de OSK de l3/r3
  (`parse_binding` aceita tokens virtuais) — fim da perda de dados. **Emulação**
  reconcilia todos os status ao "Atualizar"/trocar de aba. **Status** diffa o
  repaint a 10 Hz (fim do jank) + guards de inflight nos 3 pollers. **Perfis**
  "Ativar" async (não trava a GUI). **Lightbar** "Apagar" persiste no draft.
  Fim do busy-loop `idle_add` da janela compacta; guard de refresh por-mixin.
- **FakeController sequestrava o socket de produção** (BUG-FAKE-SOCKET-SYNC-01):
  um daemon fake cru (`HEFESTO_DUALSENSE4UNIX_FAKE=1` sem nome de socket) usava o
  socket de produção e a GUI passava a falar com ele ("Conectado Via USB"
  fantasma). O nome do socket agora é derivado do próprio switch de fake
  (`ipc_socket_name`), isolando fake/produção de forma automática.
- **`.deb` não empacotava as regras udev 76/77** (PACKAGING-UDEV-DEB-PARITY-01):
  sem a 76 o touchpad do DualSense brigava com a emulação de mouse; sem a 77 a
  lightbar/player-LED via sysfs não gravava. Agora o `.deb` empacota 70/71/72/76/77
  em paridade com o install nativo, e só empacota units systemd que funcionam nesse
  contexto.

## [3.10.0] — 2026-06-28

### Added

- **Applet COSMIC: "Fechar painel" e "Sair (desligar Hefesto)" no popover**: o
  popover do applet ganhou dois itens. "Fechar painel" fecha a janela da GUI
  (manda SIGTERM só ao processo `-gui`) mantendo o daemon vivo — o controle segue
  funcionando. "Sair (desligar Hefesto)" para o daemon via `systemctl --user stop`
  (saída limpa; como o serviço é `Restart=on-failure`, não ressuscita) — religue
  com `hefesto-dualsense4unix daemon enable`. Antes só o tray GTK tinha "Sair", e
  no COSMIC o tray usado é o applet, que só tinha "Abrir painel".
- **Seletor de controle: config de output por-controle**
  (FEAT-DS-CONTROLLER-SELECTOR-01): com 2+ controles, dá pra escolher um ALVO e
  as ações de output (lightbar, gatilhos, player-LED, rumble, mic-LED) passam a
  mirar SÓ ele — resolve o "ambos mostram Player 1" (seleciono o Controle 2 →
  seto o LED dele como Player 2) e permite cores/perfis diferentes por controle.
  O backend ganhou um alvo guardado pela KEY estável (serial/MAC), o `_for_each`
  o respeita (e cai em broadcast se o alvo desconectar), e há `set_output_target`
  /`get_output_target_index`. Exposto por IPC `controller.target.set` +
  `output_target_index` no `daemon.state_full`; pela CLI
  `hefesto-dualsense4unix controller target <n|all>` e `controller list`; por um
  seletor no banner da GUI e na lista do popover do applet COSMIC (ambos só
  aparecem com 2+ controles). Padrão = "Todos" (broadcast, idêntico ao histórico
  — não afeta o caso de 1 controle).
- **Co-op local: cada controle vira um jogador (P1, P2, …)**
  (FEAT-DS-COOP-LOCAL-01): novo modo opcional em que cada DualSense físico ganha
  seu PRÓPRIO gamepad virtual (com grab do controle real) — duas pessoas jogam
  co-op local de verdade. Antes o multi-controle era "N controles, 1 player"
  (output em broadcast, input só do primário → os dois apareciam como P1). O novo
  `CoopManager` adiciona uma camada de jogadores secundários sem tocar no caminho
  do P1; o poll loop repassa cada controle ao seu vpad. Liga/desliga por
  `hefesto-dualsense4unix coop on|off|status` ou IPC `coop.set` (persiste no
  reboot); exige a emulação de gamepad ligada + 2+ controles. Estado em
  `daemon.state_full` (`coop.enabled`/`coop.players`). Fora de escopo (fase
  futura): rumble do jogo por jogador e player-LED por índice.
- **Multi-controle visível no tray, na GUI e no applet COSMIC**
  (FEAT-DS-MULTI-CONTROLLER-01): `daemon.state_full` passou a expor um bloco
  `controllers` (um item por controle físico, com `transport` e `is_primary`).
  Com 2+ controles conectados, a aba Status mostra "N controles: **BT** + USB"
  (primário em negrito), o item de status do tray ganha " · N controles (BT +
  USB)", a janela compacta lista os transportes e o popover do applet COSMIC
  exibe uma linha "Controles: 2 (BT + USB)". Degrada com graça em daemon antigo
  sem o bloco (a linha some) e em falha de IPC.
- **Dropdowns viram botões segmentados (imunes ao bug de foco do COSMIC)**
  (FEAT-DS-COMBO-TO-SEGMENTED-01): combos com poucas opções (seletor de controle,
  "Aplica a:" dos perfis) deixaram de ser `GtkComboBox` — cujo popup o cosmic-comp
  fechava sozinho ao abrir (cosmic-epoch#2497 + NVIDIA, não era bug nosso) — e
  viraram botões segmentados sem popup. Mesma API por-ID; nenhum menu para piscar.

### Fixed

- **TODOS os combos/menus da GUI piscavam e fechavam ao clicar**
  (BUG-COMBO-POPUP-FLICKER-02): a causa real era o render a 10 Hz. Os sticks do
  DualSense TREMEM em repouso, então os labels "X: 128 Y: 127" mudavam de largura
  a cada tick → `queue_resize` → re-layout da janela → fechava qualquer popup
  aberto (em XWayland E Wayland). Agora os renders (vivo 10 Hz e lento 2 Hz)
  pausam enquanto houver um grab GTK ativo (`Gtk.grab_get_current()`), ou seja,
  enquanto um popup está aberto — retomam sozinhos ao fechar. Inclui também o
  endurecimento do combo do seletor para refresh idempotente
  (BUG-CONTROLLER-SELECTOR-COMBO-FLICKER-01: só toca o GTK quando rótulos/posição/
  visibilidade mudam). Testes de regressão cobrem os dois.
- **Popover do applet COSMIC estourava a tela (itens de baixo cortados)**: com
  status + seletor de alvo + mic + perfis + ações, o popover passava da altura
  útil e os botões finais ("Abrir/Fechar painel", "Sair") ficavam cortados sem
  rolagem. Todo o conteúdo agora vai num `scrollable` limitado em altura
  (`max_height`), então nada some e dá pra rolar até o fim.
- **Corrupção do link Bluetooth com 2 controles (USB+BT) — `DualSense input CRC's
  check failed`** (BUG-MULTI-CONTROLLER-BT-CRC-CONTENTION-01): com um DualSense por
  USB e outro por Bluetooth, o loop `sendReport` da pydualsense (read+write em
  hidraw sem pausa, na taxa do controle) rodava em 2 threads e saturava o
  controlador USB — e o adaptador BT vive no mesmo controlador (família do storm),
  degradando o link e matando o output do controle BT. `_PinnedPyDualSense` agora
  sobrescreve `sendReport` com um throttle por ciclo (`REPORT_THREAD_THROTTLE_SEC`,
  ~125Hz, env-configurável). Validado ao vivo: de CRC fails recorrentes para **0**
  com os 2 conectados; gatilhos/rumble/player-LEDs estáveis em USB e BT. O INPUT
  vem do evdev, então o throttle não afeta a responsividade.
- **Lightbar (cor) por Bluetooth — RESOLVIDO** (FEAT-DS-LIGHTBAR-SYSFS-01): a cor
  não obedecia por BT (gatilhos/rumble/player-LED já funcionavam). A causa era
  contenção de DOIS escritores: o kernel `hid_playstation` é dono da lightbar
  (LED class device) e a reafirmava, enquanto a escrita crua por hidraw da
  pydualsense (seq-tag BT fixo) disputava e perdia — só na cor. Agora a cor vai
  pela rota sysfs do kernel
  (`/sys/class/leds/<inputN>:rgb:indicator/{multi_intensity,brightness}` + os
  `:white:player-N/brightness`), que monta o report certo (CRC + seq) IGUAL em USB
  e BT; e a pydualsense para de disputar (limpa os bits de flag de lightbar `0x04`
  e player `0x10` no report quando o sysfs está ativo). Mapeia controle→nó por MAC;
  só usa sysfs se o nó for gravável (regra udev nova `77-dualsense-leds.rules`,
  aplicada pelo install), senão cai no caminho pydualsense sem regressão. Validado
  ao vivo por BT.
- **Botões do rodapé da GUI sumiam sob o tiling do COSMIC**: os 4 botões
  (Aplicar/Salvar/Importar/Restaurar) ficavam cortados porque o `GtkNotebook`
  exigia altura mínima grande (puxada pelas abas maiores) e a janela não encolhia.
  Agora as páginas são roláveis (`GtkScrolledWindow`), os botões vão num
  `GtkFlowBox` (quebram em 2 colunas quando estreito) e a janela tem tamanho
  mínimo — os 4 botões aparecem em qualquer largura. Validado visualmente.
- **Comandos da CLI agora falam com o daemon (não abrem um 2º controle)**:
  `profile activate`, `test trigger` e `test rumble` tentam o daemon vivo por IPC
  antes de cair no hardware direto. Antes abriam um controller próprio e disputavam
  o hidraw com o daemon (mesma família do bug da lightbar), e o `profile activate`
  nem trocava o perfil em uso. O subcomando standalone `emulate xbox360` (que
  duplicava o gamepad do daemon) foi removido — a máscara de gamepad do daemon já
  cobre o caso.
- **Perfil com modo de gatilho inválido é rejeitado na validação** (não mais só no
  apply, em runtime): `TriggerConfig.mode` ganhou validação contra o conjunto
  canônico de efeitos.
- **Endpoint Prometheus `/metrics` agora realmente sobe** quando `metrics_enabled`
  (o subsystem nunca era iniciado — feature morta), e o multiplicador de rumble
  auto reportado no `state_full` passou a vir da política viva (antes ficava preso
  em 1.0).
- **GUI mais fluida e robusta**: o toggle de mic e os 2 fetches periódicos do tray
  saíram da thread GTK (não travam mais a UI por segundos); o I/O de disco de
  salvar/importar/restaurar perfil também foi para worker; as statusbars deixaram
  de empilhar mensagens (no máx. 1 por contexto). Abrir a GUI não dispara mais um
  "Off" de gatilho no controle, e "novo perfil" não cria mais um filtro quebrado.
- **`uninstall.sh` agora remove o AppImage em `~/.local/bin`** e as regras udev
  76/77 (faltava limpar esses rastros).

### Conhecido (TODO)

- **Config por-controle é "ao vivo" (não persiste)** (FEAT-DS-CONTROLLER-SELECTOR-01):
  o alvo de output vale enquanto o controle estiver conectado. O re-apply de
  perfil no hotplug e a troca de perfil seguem GLOBAIS nesta fase (o `_desired`
  não é por-controle); persistir a config por-controle entre reconexões fica para
  uma fase futura.

## [3.9.0] — 2026-06-27

### Added

- **Troca de perfil por hotkey no controle (PS + D-pad)**: `PS + ↑` vai pro
  próximo perfil e `PS + ↓` pro anterior (com wrap-around), aplicando
  triggers/LEDs/key_bindings pelo mesmo caminho do `profile.switch` (IPC). Como
  feedback in-hand, o lightbar pisca antes de pintar a cor do perfil novo. Antes
  os combos ficavam `disabled_until_wired` (disparavam com callback nulo mas ainda
  comiam o D-pad); agora trocam de verdade e a aba Emulação anuncia o combo em vez
  de "em desenvolvimento". Gesto explícito arma um lock manual contra o autoswitch.
  (FEAT-HOTKEY-PROFILE-CYCLE-01)
- **Watchdog de evdev obsoleto (auto-cura do "controle morto sem erro")**: após
  uma re-enumeração do controle (storm -71 / replug rápido) o kernel cria um novo
  `/dev/input/eventN`, mas o `read_loop` podia seguir preso no fd antigo **sem
  receber ENODEV** — controle morto sem nenhum erro logado. O poll loop agora
  cruza HID × evdev: com o HID conectado, se o node canônico do evdev mudou,
  reabre o reader. É **idle-safe** — só dispara por troca real de node, nunca por
  ociosidade (ficar parado não reabre nada). (FEAT-DS-EVDEV-WATCHDOG-01)

### Changed

- **`DEFAULT_PS_LONG_PRESS_MS` agora é 0 (long-press do PS desligado por padrão)**:
  o modo jogo passa a ser SÓ pelo combo deliberado PS+Options. Antes, o default
  1000ms fazia o toque de "abrir Steam" que passasse de ~1s **alternar o modo jogo
  sem querer** (modo-jogo acidental). Agora isso vem corrigido de fábrica — não
  depende mais de um `environment.d` na `$HOME` (que uma formatação apagava).
  Quem quiser o gesto de volta: `HEFESTO_DUALSENSE4UNIX_PS_LONG_PRESS_MS>0`.
  Atualizados os 4 pontos (constante, env default, DaemonConfig, fallback do
  subsystem) + testes. (FEAT-EMULATION-GAMEMODE-COMBO-01)
- **Auto-start do daemon no boot agora é default no install** (`install.sh` sem
  `--no-...`/com `--yes` habilita): o controle só funciona com o daemon rodando;
  exigir passo manual após cada boot/formatação contrariava "instala tudo".
- **Seletor de gamepad da aba Emulação realça o modo ativo**: o botão do modo
  atual (Desligado / DualSense (PS) / Xbox 360) fica destacado em roxo (classe
  `.hefesto-active-mode`, mesmo visual da política de rumble), refletindo o estado
  vindo do daemon — antes nada indicava qual estava selecionado.

### Fixed

- **Daemon órfão disputando o socket IPC** (GUI/applet/CLI falando com o daemon
  errado → "nada aplica"): o lock de instância única do daemon era sempre
  `"daemon"`, então um daemon de socket ISOLADO (`run.sh --fake`, smoke) fazia
  SIGTERM-takeover do daemon de PRODUÇÃO; o systemd ressuscitava o real e sobravam
  daemons órfãos em ping-pong. Agora **(1)** o nome do lock é derivado do socket
  (fake/smoke/custom ganham pid-lock isolado e NUNCA matam o real;
  `single_instance_name()`), e **(2)** o `run.sh` se recusa a subir um daemon de
  PRODUÇÃO quando o serviço do systemd já está ativo (use `--fake`, pare o serviço,
  ou `--force`). (BUG-MULTI-INSTANCE-ISOLATED-SOCKET-01, BUG-MULTI-INSTANCE-RUNSH-GUARD-01)
- **Controle MORTO no jogo mesmo com gatilhos/cores aplicados** (regressão de
  gameplay): o forward do gamepad virtual no poll loop estava DENTRO dos dois
  gates de emulação de desktop — `_paused` (via o `continue` do gate de pausa) e
  `_emulation_suppressed` (via `emu_active`). Como o controle físico fica
  EVIOCGRAB-grabado quando o gamepad está ligado (fonte única), entrar em "modo
  jogo", pausar, ou renascer pausado no boot deixava o jogo sem ver NADA: real
  escondido + virtual mudo. Agora o forward do gamepad é gateado SÓ pelo
  grace-period (anti-ghost-input) e independe de pausa/supressão; mouse/teclado
  seguem suspensos no modo jogo. (FEAT-DS-GAMEPAD-ALWAYS-LIVE-01)
- **GUI "Modo jogo" usava `daemon.pause` (persistente) → controle nascia morto
  após reboot**: o botão (e o applet COSMIC) agora usam `daemon.emulation.suppress`
  (transitório, paridade com o combo PS+Options), que NÃO persiste `paused.flag`.
  O label "Modo jogo" passa a refletir o estado certo e o tooltip deixou de
  mentir. (FEAT-DS-GAMEMODE-SUPPRESS-01)
- **Daemon a 100% de CPU e inresponsivo ("os botões não aplicam")**: cada
  desconexão normal de cliente IPC (a GUI/applet fecham o socket no timeout de
  0,25s) levantava `BrokenPipeError`/`ConnectionResetError` no `writer.drain()`,
  logado com `exc_info=True` → o ConsoleRenderer renderizava um traceback rico COM
  locals (todo o grafo do daemon) a ~5×/s, fritando uma CPU e despejando ~950
  linhas/s no journal numa espiral. Agora desconexão de cliente é logada em
  `debug` sem traceback. (BUG-IPC-DISCONNECT-STORM-01)
- **Rodapé "Aplicar" nunca aplicava os key_bindings editados na aba Teclado**:
  `to_ipc_dict()` omitia `key_bindings` e o `DraftApplier` não tinha seção de
  teclado — só `profile.switch` empurrava bindings ao device. Agora "Aplicar"
  resolve e aplica os bindings ao device vivo (None → DEFAULT_BUTTON_BINDINGS;
  dict → override) sem reativar perfil. (BUG-FOOTER-APPLY-IGNORA-KEYBINDINGS-01)
- **"Aplicar"/"Parar" do Rumble matavam o rumble do JOGO**: "Aplicar" com sliders
  em 0 (o default) gravava `rumble_active=(0,0)`, reasserido a 5Hz, sobrescrevendo
  a vibração in-game. Agora (0,0) vira passthrough (`rumble_active=None` — o jogo
  controla), e há um botão **"Devolver rumble ao jogo"** na aba Rumble (antídoto
  do "Parar", antes só acessível pela CLI). (BUG-RUMBLE-APPLY-KILLS-GAME-01,
  FEAT-RUMBLE-PASSTHROUGH-GUI-01)
- **`run.sh --fake` sequestrava o socket de PRODUÇÃO**: o modo fake (setters
  no-op, sem HID/evdev) não isolava o socket IPC e, via single-instance "última
  vence", tomava o lugar do daemon real — GUI/applet/CLI passavam a falar com um
  daemon fake e "nada aplicava" no controle. Agora isola o socket como o `--smoke`
  já fazia. (BUG-RUN-FAKE-HIJACK-PROD-SOCKET-01)
- **Ligar o Mic do DualSense podia reabrir o storm -71 sem aviso**: a GUI/applet/
  CLI removiam a supressão do WirePlumber sem checar o quirk de áudio USB. Agora
  avisam (sem bloquear) quando o quirk não está ativo na sessão, e o `install.sh`
  recomenda aplicá-lo. Não mexe no cmdline (gerido pela toolchain pessoal).
  (BUG-MIC-ON-SEM-QUIRK-REABRE-STORM-01)
- **Suíte de testes não era hermética e falhava na máquina do mantenedor**: os
  testes liam o `~/.config/hefesto-dualsense4unix` REAL (flags de sessão de
  gamepad/mouse/pause, perfis); numa máquina com a emulação de gamepad LIGADA de
  verdade, 3 testes de dispatch de mouse/teclado falhavam (a CI passava só por
  rodar em HOME limpo). O `conftest` agora isola `XDG_CONFIG_HOME`/data/cache/
  state por teste. (BUG-TEST-CONFIG-LEAK-01)
- **mypy quebrava o gate de CI**: 2 erros novos no `backend_pydualsense.py`
  (subclasse de `pydualsense` Any + anotação de retorno faltando) e 6 legados em
  `trigger_effects.py` (`arg-type`) e `tray.py`
  (`func-returns-value`/`unused-ignore`) — todos corrigidos; `mypy src` limpo.
- **Botões da aba Emulação não faziam nada ao clicar** (gamepad/máscara,
  pausar/retomar, Steam Input e mic): os `<signal handler="...">` existiam no
  `main.glade`, mas as chaves não tinham sido adicionadas ao dict de
  `builder.connect_signals()`. Como o app fia sinais por dict explícito (não por
  `self`), o GTK não achava o callback e o clique era no-op. Adicionadas as 9
  entradas faltantes + teste estático (`test_glade_signal_handlers.py`) que trava
  a regressão garantindo que todo `handler` do glade esteja registrado.
  (BUG-GUI-EMULATION-HANDLERS-UNWIRED-01)
- **`uninstall.sh` assimétrico**: passa a remover o drop-in WirePlumber **53**
  (disable-output, gerado junto do 52) e o **91** do `environment.d` (modo-jogo) —
  antes ficavam órfãos. Mantém o princípio de uninstall simétrico ao install.

### Added

- **Suporte a MÚLTIPLOS DualSense conectados** (FEAT-DS-MULTI-CONTROLLER-01): os
  gatilhos adaptativos, lightbar, rumble e o **perfil ativo** passam a ser aplicados a
  **TODOS** os controles conectados, com **hotplug** (plugou, já recebe o perfil). A
  emulação (mouse / gamepad virtual / teclado) permanece no **controle primário** (um
  só leitor/grab, sem duplicação). O backend HID foi reescrito de single para
  multi-device: um handle por controle, aberto por `path` via hidapi e indexado pelo
  serial/MAC (a `pydualsense` não é multi-device nativa), com fan-out de escrita e
  reconciliação de hotplug no `connect()`. `controller.list` (IPC) agora lista os N
  controles. (Limitações conhecidas documentadas na sprint: modo-jogo + gamepad virtual,
  e coordenação inputoutput do primário com 2+ controles.)
- **Toggle do microfone do DualSense (liga só quando precisar)**: o mic embutido
  vem suprimido por padrão (não vira microfone padrão / sem spam), e agora há como
  ligá-lo sob demanda para jogos que pedem mic — o quirk segura o storm com o mic
  ativo. Exposto em três lugares: CLI `hefesto-dualsense4unix mic on|off|status`,
  botão na aba Emulação da GUI, e ação no applet COSMIC. Reusa
  `scripts/fix_wireplumber_default_source.sh` (`--enable-mic`/`--disable-source`).
  (FEAT-DUALSENSE-MIC-TOGGLE-01)
- **Regra udev 76 (touchpad ignorado pelo libinput) agora no install padrão**:
  `76-dualsense-touchpad-libinput-ignore.rules` passa a ser instalada por default
  (incondicional, como 70/71/72) em `install.sh`/`scripts/install_udev.sh` e no
  caminho `.deb`/Flatpak (`scripts/install-host-udev.sh`). O kernel `hid_playstation`
  expõe o touchpad do DualSense como ponteiro libinput separado que briga com a
  emulação analógica do hefesto (cursor "engasgado"); a regra deixa o hefesto como
  única fonte de cursor. Não-destrutiva e reversível (remover o arquivo).
  Trigger de `input` aplicado; vale de fato após replug/relogin do controle.
  (FEAT-DUALSENSE-TOUCHPAD-IGNORE-01)
- **Touchpad move o cursor (fonte única, suave)**: complementa a regra 76 — agora
  que o libinput ignora o touchpad, o próprio daemon lê o `event14`
  (`ABS_X`/`ABS_Y` + `BTN_TOUCH`) e o converte em movimento do cursor (REL_X/REL_Y
  via mouse virtual). Como há **uma só fonte** de ponteiro, acaba o "engasgo" da
  briga libinput×emulação. Acumula o delta por tick com **carry sub-pixel** (sem
  travadas em movimento lento) e escala por `mouse_speed`. Respeita o modo-jogo:
  o cursor só anda quando a emulação está ligada e não-suprimida; ao suprimir
  (PS+Options) o movimento acumulado é descartado para o cursor não "pular" ao
  religar. Levantar e reapoiar o dedo não causa salto. (FEAT-DS-TOUCHPAD-CURSOR-B4)
- **Gamepad virtual com máscara DualSense ou Xbox (integrado ao daemon)**: o
  bridge — antes um processo CLI avulso (`emulate xbox360`) que abria um SEGUNDO
  leitor do controle e causava **input dobrado** — virou um subsystem do daemon
  (1 leitor → fan-out). Duas máscaras: **DualSense** (VID/PID Sony, prompts de
  PlayStation, default) e **Xbox 360** (fallback p/ jogos XInput-only). Faz
  `EVIOCGRAB` do controle real enquanto ativo (o jogo vê só o virtual, sem
  duplicar) e é mutuamente exclusivo com a emulação de mouse. Liga/desliga +
  máscara persistem no boot. Exposto na CLI `hefesto-dualsense4unix gamepad
  on|off|status [--flavor dualsense|xbox]`, no IPC `gamepad.emulation.set` e na
  aba Emulação da GUI. (FEAT-DS-GAMEPAD-FLAVOR-01)
- **GUI auto-suficiente: botões de gamepad, modo-jogo e Steam Input**: a aba
  Emulação agora liga/desliga o gamepad virtual (Desligado/DualSense/Xbox),
  pausa/retoma a emulação (modo jogo, via `daemon.pause`/`resume`) e verifica/
  desliga o Steam Input (que conflita com o daemon) — tudo sem precisar do
  terminal. (FEAT-DS-GUI-SELF-SUFFICIENT-01)
- **Storm-watch opt-in (`--with-storm-watch`)**: serviço de usuário que registra
  o storm USB (-71) num log dedicado e legível
  (`~/.local/state/hefesto-dualsense4unix/storm.log`), replicável e sobrevivente
  a reboot (sem `/tmp`, sem sudo). O journald já guarda tudo; isto é só um recorte
  fácil de ler. Simétrico no uninstall. (FEAT-DS-STORM-WATCH-01)

## Histórico anterior — 3.8.3 e abaixo

As 27 versões de **3.8.3 (2026-06-26) até 0.1.0 (2026-04-20)** saíram
deste arquivo na faxina de lançamento: eram ~1,7 mil linhas de notas do ciclo
pré-público. Elas continuam íntegras no arquivo de processo, preservado na tag
`arquivo/processo-pre-1.0`:

```bash
git show arquivo/processo-pre-1.0:CHANGELOG.md            # o changelog completo
git show arquivo/processo-pre-1.0:CHANGELOG.md | less     # navegável
```

O que está lá, em ordem:

| Versão | Data |
|---|---|
| 3.8.3 | 2026-06-26 |
| 3.8.2 | 2026-05-23 |
| 3.8.1 | 2026-05-22 |
| 3.8.0 | 2026-05-22 |
| 3.7.0 | 2026-05-22 |
| 3.5.0 | 2026-05-21 |
| 3.4.3 | 2026-05-17 |
| 3.4.2 | 2026-05-17 |
| 3.4.1 | 2026-05-17 |
| 3.4.0 | 2026-05-16 |
| 3.3.1 | 2026-05-16 |
| 3.3.0 | 2026-05-16 |
| 3.2.0 | 2026-05-16 |
| 3.1.1 | 2026-05-16 |
| 3.1.0 | 2026-05-16 |
| 3.0.0 | 2026-04-27 |
| 2.3.0 | 2026-04-24 |
| 2.2.2 | 2026-04-24 |
| 2.2.1 | 2026-04-23 |
| 2.2.0 | 2026-04-23 |
| 2.1.0 | 2026-04-23 |
| 2.0.0 | 2026-04-23 |
| 1.2.0 | 2026-04-22 |
| 1.1.0 | 2026-04-22 |
| Pre-1.1.0 (incremental) | 2026-04-22 |
| 1.0.0 | 2026-04-21 |
| 0.1.0 | 2026-04-20 |
