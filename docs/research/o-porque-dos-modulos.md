# O porquê dos módulos

A docstring de um módulo diz o CONTRATO: o que ele faz, por que, e para onde olhar. A história da
decisão (a medição, a auditoria, o fato substituído, a citação) mora aqui e nos documentos de
tema. Cada seção abaixo guarda, sem corte, o que a docstring dizia antes de virar contrato em
13/10/2026 (A-DOCSTRING-DIZ-O-CONTRATO-E-A-HISTORIA-MORA-NO-DOCUMENTO-01). O que lá se chama «aqui
embaixo» ou «acima» fala do arquivo de origem.

Quem for acrescentar história a um módulo acrescenta aqui, na seção dele, e mantém a docstring
curta: a catraca `scripts/check_docstring_longa.py` só deixa o total de linhas em docstrings de mais
de dez linhas descer.

Seções: [identity](#identity), [nivel_do_microfone](#nivel_do_microfone), [dualsense_bt_audio](#dualsense_bt_audio), [external_mask](#external_mask), [bt_mic](#bt_mic), [ControllerOverrides](#controlleroverrides), [frases_banidas](#frases_banidas), [a_ponte_em_fatias_no_ar](#a_ponte_em_fatias_no_ar), [test_a_secao_cabe_o_painel_aberto](#test_a_secao_cabe_o_painel_aberto), [test_a_janela_estica_com_teto](#test_a_janela_estica_com_teto), [test_o_cadeado_da_moldura_nunca_sai_da_janela](#test_o_cadeado_da_moldura_nunca_sai_da_janela), [apply_game_rumble](#apply_game_rumble), [test_o_lar_de_mentira_nao_acorda_o_portal](#test_o_lar_de_mentira_nao_acorda_o_portal).

## identity

`src/hefesto_dualsense4unix/daemon/subsystems/identity.py (docstring do módulo)`. O "Controle N" estável de cada DualSense: o lugar do MAC na fila de preferência.

~~~~text
Registro de identidade MAC→posição na mesa (COR-01, sprint cores-e-led).

O "Controle N" que a usuária vê (rótulos, cor automática da lightbar, LED do
número do controle) era a POSIÇÃO no dict de handles do backend (+1) — replug
reinsere no fim e o número embaralhava. Este registro dá a cada DualSense um
lugar ESTÁVEL na fila, keyed pelo MAC normalizado (12 hex — o mesmo
``norm_mac`` do backend, estável entre USB e BT):

- 1ª aparição de um MAC → entra no FIM da ordem de preferência, atribuição
  LAZY na primeira consulta (``slot_for``) — é isto que faz a cor automática
  nascer certa no MESMO tick de hotplug em que o backend abre o handle (D1);
- desconectar mantém o lugar do MAC na fila — replug recupera o mesmo
  número (D2). Sem roubo LRU (cortado: YAGNI);
- R-15 (auditoria 23/07): DENTRO de um boot, número é do MAC e NINGUÉM
  expira. A expiração por "sessão esvaziou" (o ramo ``_saw_connected`` do
  ``sync_connected``) foi REMOVIDA: a expiração era assimétrica (só o lado
  DualSense expirava; o registro dos externos nunca expirou) e trocava
  cor/número de dono conforme a ORDEM DE WAKE — desligar os dois DualSense
  e religar em ordem invertida devolvia o 1 ao que voltasse primeiro. Pior:
  entre a expiração e a reatribuição, ``_ds_reserve()`` (external_identity)
  lia piso 0 no meio do tick externo e abria janela de DUPLICATA — a queixa
  "dois player 1, dois player 2";
- R-23 (auditoria 25/07): o número TAMBÉM sobrevive ao BOOT. Era aqui que a
  queixa "ao abrir os jogos ou o perfil, os controles se reenumeram e nunca
  sei o que é o quê" nascia: o ``load`` descartava o ``controllers.json``
  inteiro quando o ``boot_id`` do arquivo diferia do da máquina, então TODO
  reboot renumerava por ordem de conexão. Pior em contêiner/Flatpak, onde
  ``/proc/sys/kernel/random/boot_id`` some: sem boot_id o load abortava e
  bastava REINICIAR O DAEMON para renumerar tudo. O mapa é keyed por MAC —
  e MAC não muda no reboot: ele é IDENTIDADE, não sessão. A única
  renumeração automática que sobrou é a de SCHEMA (arquivo gravado por uma
  versão que numerava de outro jeito, ver Persistência); renumerar por
  vontade do usuário continua sendo o GESTO explícito ("Renumerar agora" →
  ``compact``);
- R-24 (auditoria 25/07): a atribuição deixou de ser SÓ lazy. ``slot_for``
  só é chamado pelo provider de cor (caminho de output); enquanto nenhum
  DualSense tivesse sido consultado, o registro ficava VAZIO e o piso que
  os externos leem (``_ds_reserve``) valia 0 — o Pro Nintendo tomava o slot
  1 no primeiro tick de externo e os DualSense herdavam 2 e 3 (o "não
  existe Controle 1" medido ao vivo). Agora ``sync_connected`` (tick lento,
  que roda ANTES do tick dos externos no mesmo laço do lifecycle) ATRIBUI
  lugar a todo DualSense conectado que ainda não tem — quem está na mesa
  ocupa 1..N antes de qualquer externo pedir número;
- NUM-01 (25/07): **o que se persiste deixa de ser um número absoluto**.
  R-15 e R-23 curaram a instabilidade ("cor e número trocavam de dono")
  prendendo o NÚMERO ao endereço para sempre; o preço apareceu medido no
  ``controllers.json`` da instabilidade: com um só DualSense ligado, ele exibia 2 —
  porque o 1 estava RESERVADO a um endereço que não estava na mesa
  ("ninguém aceita ser o jogador 2 de si mesmo"). Os dois requisitos são
  verdadeiros ao mesmo tempo, e a saída é separar os dois conceitos que
  eram o MESMO inteiro:

  - IDENTIDADE é o endereço, e o que fica gravado dele é o LUGAR NA FILA
    (a ordem de preferência: A vem antes de B) — permanente, estável entre
    sessões e entre boots, exatamente como R-15/R-23 exigem;
  - POSIÇÃO NA MESA é 1..N entre QUEM ESTÁ PRESENTE AGORA — derivada a cada
    consulta (``slot_for``), nunca persistida como número.

  Com os dois na mesa, a fila ``[A, B]`` dá A=1 e B=2 (estabilidade); com só
  o B ligado, a MESMA fila dá B=1 (naturalidade), e quando A volta cada um
  recupera o seu. Fechar a lacuna deixa de ser um gesto e passa a ser
  aritmética. O critério que resume: **nunca existe um jogador 2 sem um
  jogador 1**;
- **D-30 / ORDEM-DE-CHEGADA-01 (decisão, 15/08/2026, 03:54)**: o número
  segue a **ordem de conexão daquele momento**, e não mais o lugar que o
  endereço ganhou num dia qualquer do passado — *"deve ser lembrado por ordem
  de conexão naquele momento apenas. Não uma imagem fixa salva por mec"*. Isto
  REVERTE em parte R-15 e R-23, e por isso vem com as duas garantias que
  aquelas auditorias compraram, escritas aqui como invariante:

  - a **FILA DO MOMENTO** (``_chegada``) é o que ordena a exibição. A fila
    guarda, por key, a **ONDA** em que a casa VIU aquele controle chegar
    (:data:`JANELA_DE_ONDA_SEC`) — não um carimbo de relógio de parede, e
    nada disso vai para o disco;
  - **empate de onda desempata pelo GRAVADO** (o ``rank``). Dois controles
    vistos na MESMA olhada para a mesa (o mesmo ``sync_connected``, o mesmo
    tick do provider) chegaram, para a casa, ao mesmo tempo: aí o registro
    NÃO inventa uma ordem, ele lê a que já tinha. É este degrau que faz o
    restart do daemon com quatro controles já ligados não embaralhar nada
    (R-23) — quem sobrevive ao restart é o gravado, e é dele que a ordem
    renasce;
  - **a marca de chegada NUNCA é solta dentro da sessão** — quem cai e volta
    recupera a onda que tinha, e portanto o MESMO número (D2/R-15). É a
    diferença entre esta entrega e a renumeração por ORDEM DE WAKE que R-15
    arrancou em 23/07: lá, religar dois controles em ordem invertida trocava
    o dono do 1; aqui, os dois voltam ao que eram porque a onda deles é a de
    quando chegaram, não a de quando voltaram;
  - **CONGELAR é gravar** (:meth:`_congelar_locked`): quando a mesa fica
    :data:`JANELA_MESA_ESTAVEL_SEC` sem entrar nem sair ninguém, a ordem do
    momento é escrita na FILA GRAVADA — os ``rank`` dos PRESENTES são
    permutados entre si, na ordem de chegada. O conjunto de ``rank`` não
    muda, só o dono de cada um: nenhum posto some, nenhum vale 0 no meio do
    caminho, e por isso a janela de DUPLICATA que R-15 mediu
    (``_ds_reserve`` lendo piso 0) não pode reabrir. Depois de congelada, a
    ordem do momento e a gravada dizem a MESMA coisa — e é a gravada que
    atravessa o restart e o reboot, exatamente como R-23 exige.

  O que continua valendo de R-15/R-23, sem asterisco: nada expira, o lugar
  do ausente não é dropado, e o "Renumerar agora" (``compact``) segue sendo
  o gesto explícito do usuário;
.. note::

   **"D9" AQUI NÃO É O "D9" DO DESENHO.** Neste módulo ``D9`` é a decisão do
   *slot volátil* (abaixo). Em
   o registro «O-QUE-O-USUARIO-DESENHOU-o-todo-por-aba» de 26/08/2026 ``D9`` é
   outra coisa — a decisão dos três botões de sensor na aba Controles. Os dois
   documentos estão entre os primeiros que quem chega abre, e a colisão já
   custa uma busca errada por leitura; registrada em 29/08/2026 para não custar
   duas.

- o vpad (MAC forjado ``02:fe:...``) NUNCA ganha slot (D9) — o filtro
  existe aqui além do filtro de enumeração do backend, porque outros
  chamadores (describe/co-op) também consultam;
- key sem MAC 12-hex (fallback ``path:...`` de firmware sem serial) ganha
  slot VOLÁTIL: vale na sessão, nunca é persistido (D9 — path muda entre
  boots).

  **O QUE ISSO CUSTA A UM USUÁRIO, escrito em 29/08/2026 porque a mesa desta
  casa NÃO TEM COMO REVELAR:** para quem tem um controle sem serial de 12 hex,
  a memória por identidade **não funciona nunca** — nem os LEDs, nem os
  gatilhos, nem a vibração, nem o alto-falante voltam como ele deixou, em jogo
  nenhum, em sessão nenhuma. Não é degradação: é o recurso inteiro ausente, em
  silêncio, sem uma linha na tela dizendo por quê. Os cinco controles desta
  máquina de teste têm MAC de 12 hex, então **toda prova feita aqui passa** — é a
  amostra mais favorável possível, e é exatamente o que a
  ``D-A-REGUA-E-QUALQUER-MESA-NAO-A-DO-USUARIO`` (decisão, 29/08/2026) condena. Dono:
  ``O-CONTROLE-SEM-MAC-01``.

  A decisão de não persistir continua CERTA — um path que muda entre boots
  persistido é pior que nada, porque devolve a configuração de um aparelho a
  outro. O que falta não é gravar o path: é uma chave estável para quem não tem
  MAC, e é isso que a sprint procura;

- **O SEGUNDO CONDUÍTE (O-CONTROLE-SEM-MAC-01, 06/09/2026).** A key deixou de
  cair DIRETO no volátil: quando o serial falta, o registro pergunta ao
  ``cracha_provider`` (:meth:`ControllerIdentityRegistry.set_cracha_provider`),
  e só desiste depois dele — e a desistência passou a ser ANUNCIADA
  (:data:`FRASE_SEM_CRACHA`, :meth:`avisos_sem_cracha`).

  **A FORMA DA CHAVE NOVA É A FORMA DA CHAVE VELHA: 12 hex canônicos**, e isso
  não é economia de código, é o requisito. O que o crachá devolve é o MESMO
  endereço que o serial devolveria — outra estrada para o mesmo valor —, então
  o perfil, o ``sysfs_leds``, o co-op e o disco não aprendem forma nenhuma.
  Quem vem depois (``QUEM-E-QUEM-04``) abre a porta do perfil para uma forma
  que já existe.

  **QUAL crachá, e por que não os cinco.** O ensaio de 15/08 achou cinco
  candidatos que saem nos dois transportes e são estáveis byte a byte
  (``0x05``, ``0x09``, ``0x0b``, ``0x20``, ``0x22``); a MESMA linha do mapa
  (``docs/data/mapa-controles.csv``, ``identidade.cracha_nos_dois_transportes``,
  célula ``cabo_detalhe``) já dizia que quatro deles **só pareciam servir**: o
  ``0x20`` agrupa por REVISÃO DE PLACA (a data de compilação colide em PARES
  nos quatro controles desta casa), o ``0x05`` é calibração de IMU e é
  REESCRIVÍVEL pela família ``0x80``, e o ``0x22`` só distingue porque EMBUTE o
  endereço (``buf[17..22]``). Sobra o ``0x09`` — ``buf[1..6]``, o endereço
  invertido —, que é de onde o próprio ``hid_playstation`` tira o ``HID_UNIQ``.
  Por isso o provider devolve **um endereço**, não "um crachá": as duas
  estradas honestas (``0x09`` e o ``0x22`` que o embute) chegam ao mesmo valor,
  e as outras duas não são identidade de unidade.

  **Este módulo não fala com o aparelho, e não vai passar a falar.** Ler
  ``0x09`` é I/O de hidraw, e a docstring da classe promete um ``slot_for`` sem
  I/O (ele roda sob o ``_io_lock`` do backend). O provider é seam: quem sabe
  ler o aparelho é o backend; aqui só se guarda o que ele respondeu. A pergunta
  acontece no TICK LENTO (``sync_connected``, ~2 s, fora do lock) e o caminho
  quente lê só o cache;

- **o crachá NUNCA vence o serial.** Se a key já é um MAC 12-hex, o provider
  não é nem consultado — trocar a chave de quem já é lembrado apagaria a
  memória de toda mesa que hoje funciona, que é exatamente o estrago que esta
  frente existe para evitar;

- **o cache do crachá é esquecido na saída.** Ele é indexado pelo ``uniq``
  CRU (o path), e um path volta a circular: ``/dev/hidraw3`` liberado pode ser
  reocupado por OUTRO aparelho na mesma sessão. Guardar o crachá do primeiro
  não interromperia a identificação — CORROMPERIA, que é pior, e é o único
  desfecho que a ressalva do mapa exclui (*"trocar de braço, cair o rádio ou
  desligar o controle INTERROMPEM a identificação — não a corrompem"*). Então
  quem sai da mesa perde o cache, e volta perguntando de novo;
- DualSense-only (D10) é garantido pelo CHAMADOR por construção: os uniqs
  que chegam aqui vêm dos handles físicos do backend (a enumeração filtra
  por VID/PID da Sony e descarta hidraw virtual). O registro não conhece
  hardware — só strings.

Separação D3 (Refutado 2 do sprint): este slot é EXIBIÇÃO/LED. O índice de
alocação do vpad do co-op (``_next_player_index`` + ``player=1`` do
primário) fica intacto. O MAC do vpad só sai dele sem identidade de aparelho
(E3), e dois vivos nunca o repetem (``uhid_gamepad._MacsDosVpadsVivos``,
O-VPAD-DO-P1-NAO-REPETE-O-MAC-01). R-24 precisou o limite: o índice do vpad é
do JOGO (contíguo, reusado quando alguém sai) e o slot daqui é da EXIBIÇÃO; o
defeito era a LÂMPADA acender o primeiro. Hoje ``CoopManager._numero_exibido``
lê ESTE registro para a barra de player e o índice do vpad nunca chega a um LED.

Persistência (``controllers.json`` no config do app, escrita atômica
mkstemp+os.replace — padrão ``utils/session.py``): cobre o restart do daemon
E o reboot da máquina (R-23). O que governa o load é o
:data:`CONTROLLERS_SCHEMA_VERSION` do arquivo, não mais o ``boot_id``:

- versão IGUAL → a ORDEM DE PREFERÊNCIA (campo :data:`ORDER_FIELD`) é
  restaurada INTEIRA. Entradas voláteis (sem MAC 12-hex) nunca chegam ao
  disco (D9), então "descartar o volátil" é invariante do save, não
  trabalho do load;
- versão DIFERENTE/ausente → arquivo escrito por uma versão que numerava
  por outra regra; é descartado UMA vez e a sessão seguinte renumera. É o
  que cura, sozinha, a numeração torta já gravada na máquina do usuário (o
  externo segurando o slot 1 enquanto os dois DualSense exibiam 2 e 3, e
  depois o ``{"a0fa…": 1, "143a…": 2}`` que fazia o controle sozinho na
  mesa nascer jogador 2 — NUM-01);
- o ``boot_id`` continua GRAVADO, agora como âncora de diagnóstico
  (:func:`_session_anchor`, resiliente: boot_id → machine-id → ``None``).
  Ele não pode mais decidir nada sozinho — foi exatamente a fragilidade
  que renumerava tudo onde ``/proc/sys/kernel/random/boot_id`` não existe.

NUM-01: o arquivo tem UMA fila só, não duas paralelas. O campo
:data:`ORDER_FIELD` é uma LISTA ordenada de ``{"addr", "kind", "rank"}``
onde ``kind`` diz de qual registro é a entrada (:data:`KIND_DUALSENSE` /
:data:`KIND_EXTERNAL`) e ``rank`` é o lugar na fila GLOBAL — os dois lados
dividem um espaço de postos único (era esse compartilhamento que os campos
``slots``/``externals`` do schema 2 escondiam, e é dele que sai a garantia
de nunca haver dois "Controle 1"). Cada save é read-modify-write: preserva
as entradas do OUTRO ``kind`` byte a byte (:func:`merged_order_payload`) e
reescreve só as suas. O ``rank`` é GRAVADO, nunca inferido da posição na
lista: se cada save recompactasse os postos, o lado que não salvou ficaria
com valores obsoletos e a ordem RELATIVA entre um DualSense e um externo
podia inverter sozinha entre dois saves.

O ``config_dir`` é importado LAZY dentro das funções de I/O — preserva
o ponto de monkeypatch dos testes (``xdg_paths.config_dir``), padrão
``save_active_marker``. O arquivo é COMPARTILHADO com o registro dos
externos (``external_identity.py``): ``load`` e ``_save_locked`` dos DOIS
lados adquirem o mesmo ``CONTROLLERS_FILE_LOCK`` (NUMA-04) em volta do
read→``os.replace`` — fecha o lost-update dos dois escritores
independentes sem unificar os dois registros.

Hierarquia de locks (NUM-01 tornou-a explícita porque agora há travessia
nos DOIS sentidos): ``ControllerIdentityRegistry._lock`` → ``External
IdentityRegistry._lock`` → ``CONTROLLERS_FILE_LOCK``. Este registro CHAMA
os providers do lado externo segurando o próprio lock (``_assign_locked``,
``_posicao_locked``); o lado externo, por isso, é PROIBIDO de consultar
este registro segurando o dele — ``ExternalIdentityRegistry`` resolve o que
precisa daqui ANTES de adquirir o próprio ``_lock``. Inverter isso fecha um
ciclo com o ``identity.renumber``, que toma os dois na ordem canônica.

Config do automático (COR-03): o registro também guarda o estado vigente do
toggle ``auto_player_colors`` e do brilho do perfil ativo (D11), configurados
pelo ``ProfileManager.apply`` a cada ativação e consultados pelo provider de
cor injetado no backend (``make_auto_output_provider``).

R-14 (auditoria 23/07) — o automático são DUAS coisas, não uma:

- **ATRIBUIÇÃO de slot** (quem é o Controle N) acontece SEMPRE, com o
  automático ligado ou desligado. Antes, o provider fazia o early-return do
  flag ANTES de ``slot_for`` e o DualSense simplesmente não ganhava número
  enquanto o perfil tivesse ``auto_player_colors:false`` (o ``fps.json``
  do usuário) — sem número no registro, o piso dos externos (``_ds_reserve``)
  também mentia e a numeração global congelava. Atribuir é identidade;
  desligar o automático é uma opinião sobre APARÊNCIA.
- **APARÊNCIA** tem dois eixos independentes: ``auto_colors`` (a paleta da
  lightbar) e ``auto_numbers`` (o padrão de player-LED do NÚMERO do
  controle, e o LED de número dos externos). Eram o MESMO flag, então um
  clique de cor na GUI apagava a numeração de todo mundo — inclusive a dos
  externos. ``configure(enabled=…)`` mapeia o campo ANTIGO do perfil
  (``auto_player_colors``) para o eixo COR apenas; ``auto_numbers`` nasce
  ``True`` e só muda por ``configure(numbers=…)``. É a migração de default
  compatível: perfil salvo com ``auto_player_colors:false`` perde a paleta,
  nunca a numeração.
~~~~

## nivel_do_microfone

`src/hefesto_dualsense4unix/integrations/nivel_do_microfone.py (docstring do módulo)`. O medidor da luz do mic: está entrando som neste microfone agora?

~~~~text
Está entrando som NESTE microfone agora? — o medidor da luz do mic.

LUZ-DO-MIC-01, PEÇA B (03/09/2026). Esta peça responde UMA pergunta, por
controle: *está entrando som neste microfone agora?* Quem decide a luz é a
PEÇA C (`daemon/subsystems/luz_do_mic.py`); quem diz se **alguém está ouvindo**
é a PEÇA A (`integrations/quem_ouve_o_microfone.py`). Aqui só se mede.

O CONTRATO DE SAÍDA são três valores, e a diferença entre dois deles é o
coração da peça:

* ``True``  — medi, e está entrando som.
* ``False`` — medi, e não está.
* ``None``  — **não sei**. Sem canal para este controle (o do rádio não publica
  nenhum), sem ``parec`` na máquina, fluxo recém-aberto que ainda não entregou
  amostra, ou fluxo vivo que parou de entregar. ``None`` NUNCA vira ``False``:
  ``False`` diz "medi e não há som", e a luz apagaria mentindo.

## O CAMINHO, e por que é este

O pico é calculado **pelo servidor**, não por nós. O PipeWire não publica nível
de sinal por propriedade nenhuma — medido 03/09 no ``pw-dump`` inteiro, as
únicas chaves que casam com ``peak|level|rms`` são ``resample.peaks`` (um
BOTÃO, não um valor), ``linking.role-based.duck-level``, ``log.level`` e
``nice.level``: nenhuma é nível de sinal. Mas esse botão existe, e é o caminho:
``resample.peaks=true`` troca a reamostragem por ``max|x|`` do bloco. A 25 Hz o
cliente recebe 25 float32 por segundo, ou seja **100 bytes/s por canal, já
mastigados**. Do nosso lado sobra um ``struct.unpack`` de quatro bytes.

**Zero dependência nova**, e isso é requisito da PEÇA E: o ``parec`` sai do
MESMO pacote que o ``pactl`` (``pulseaudio-utils``), que o ``install.sh:506``
já declara para as três famílias. Do lado Python é só a biblioteca padrão —
o ``numpy`` NÃO está no ``pyproject.toml`` (vive no ``~/.local`` do usuário), e
importá-lo repetiria a dívida do ``playwright``, que ``test_o_install_entrega_a_luz_do_mic`` cobra.

**O modo de pico entrega o pico VERDADEIRO, e isto é medida, não confiança.**
20 s com DOIS fluxos abertos na MESMA fonte do DualSense ao mesmo tempo: o
nosso, a 25 Hz com ``resample.peaks``, deu ``max = 0,013535`` (-37,37 dBFS) em
500 amostras; uma captura CRUA de 48 kHz ao lado, verdade de campo, deu
``max = 0,013550`` (-37,36 dBFS) em 960.000 amostras. A razão entre os dois é
**0,9989** — os dois máximos distam 0,01 dB, meio passo de quantização do s16
que a captura crua usa. **Mesmo pico, com 1/960 do tráfego** (100 B/s contra
96.000 B/s).

Medido em 03/09/2026, e cada linha é uma decisão:

* ``--property=resample.peaks=true`` no argv LIGA o modo de pico — provado pela
  mordida, na MESMA fonte e no mesmo minuto: com a propriedade, ``max =
  0,013535``; sem a propriedade, ``max = 0,000245`` (-72,2 dBFS), **55 vezes menor** e
  vinte e cinco vezes abaixo do limiar de entrada. Sem a propriedade a luz
  nunca piscaria, e o defeito seria silencioso: o fluxo abre, as amostras
  chegam, e todas dizem "silêncio".
* ``--latency-msec=100`` **não é opcional**. Com o fragmento padrão a primeira
  amostra do ``parec`` chega aos **2,006 s** (e ``stdbuf`` não resolve); com a
  flag, aos 96 ms (mediana de cinco corridas). Sem a flag o medidor mede o passado
  e a luz pisca fora do tempo.

## O CUSTO, medido com ESTE módulo, por QUATRO réguas independentes

Régua: CPU por processo lida em ``/proc/<pid>/stat`` (utime+stime), janela de
30 a 40 s **descartando a partida** — o custo aparente de 18 % da primeira
corrida do levantamento era PARTIDA, não regime. Somam-se o Python deste
módulo, os ``parec`` filhos e os deltas de ``pipewire``, ``pipewire-pulse`` e
``wireplumber``. Percentuais são de **UM** núcleo; a máquina do usuário tem 16.

.. _custo-medido:

=================  ==========  ==========  ==========  ==========
canais medindo     corrida A   corrida B   corrida C   corrida D
=================  ==========  ==========  ==========  ==========
0 (piso)           0,000 %     0,000 %     0,000 %     0,000 %
1                  0,109 %     0,125 %     0,153 %     0,300 %
4                  0,325 %     0,350 %     0,357 %     0,400 %
=================  ==========  ==========  ==========  ==========

**QUATRO canais custam entre 0,33 % e 0,40 % de UM núcleo — no pior caso
0,025 % das 16 linhas da máquina de teste.** É esse o número que decide, porque a mesa é de
quatro, e ele é estável: quatro medições feitas por réguas escritas
separadamente caem numa faixa de 0,08 pontos percentuais.

O de UM canal é ruidoso de propósito (0,11 a 0,30 %) e não deve ser citado
sozinho: ele mora no chão do instrumento. O ``/proc`` conta em tiques de 10 ms,
o que dá ±0,025 pontos percentuais numa janela de 40 s, e a máquina tinha
outros processos trabalhando (``loadavg`` entre 1,2 e 2,4 durante as corridas).

O custo NÃO cresce quatro vezes — o marginal do 2º ao 4º canal é pequeno,
porque os quatro compartilham o mesmo servidor de som e o mesmo ``epoll``.

**O DEGRAU MENOR VEIO COMO DESENHO, não como recuo.** Este módulo só abre
fluxo para os ``uniq`` que :meth:`NivelDoMicrofone.seguir` receber, e o
chamador (PEÇA C, ``luz_do_mic._a_medir``) escolhe por transporte: no CABO, todo
microfone ligado (o canal já existe, e o fluxo de pico custa o 0,1 % medido
acima); no RÁDIO, só quem a PEÇA A já disse ter ouvinte, porque o nosso
``parec`` deixaria a ponte ``RUNNING`` e o controle mandaria áudio pelo rádio o
tempo todo. No mudo nada se mede. No ensaio, pelo rádio e com ninguém ouvindo,
o custo desta peça é **zero processo e zero por cento** — nada é aberto.

Amostrar por JANELAS curtas foi medido e REJEITADO: a partida é barata (45 a
280 ms), mas abrir e fechar a 0,2 Hz faz o nó piscar entre ``RUNNING`` e
``SUSPENDED``, e é exatamente esse grafo que a PEÇA A lê — o medidor passaria a
tremer a leitura da outra peça, e a ligar e desligar o isócrono USB o dia
inteiro.

## A HISTERESE, e por que a histerese tem TRÊS degraus

Sem histerese o pisca vira estroboscópio a cada sílaba. Mas o defeito tem uma
segunda porta, e a histerese custou o número desta seção: **a luz também acende
sozinha, com a sala vazia.** É o mesmo estroboscópio pelo avesso.

**A MEDIÇÃO QUE MANDOU AQUI:** 605 s (15.120 amostras) do mic do DualSense pelo
cabo, sala como o usuário deixou, ninguém falando.

=======  ==========  ==========
quantil  linear      dBFS
=======  ==========  ==========
p50      0,008713    -41,20
p90      0,011978    -38,43
p99      0,017502    -35,14
p99,9    0,041824    -27,57
p100     0,225800    -12,93
=======  ==========  ==========

O p100 é o número que decide, e ele **não é piso**: só 19 das 15.120 amostras
passam de -30 dBFS (0,126 %). São IMPULSOS isolados — um clique, uma tecla, o
tique de uma ventoinha —, cada um durando uma amostra de 40 ms. O piso
propriamente dito está lá embaixo, no p90 de -38,4 dBFS.

**Por isso subir só a amplitude é a cura errada**, e a grade mede o porquê:
mesmo a -18 dBFS a luz ainda acende sozinha duas vezes em 605 s, e a essa
altura a luz já perdeu a fala. O que separa impulso de fala não é altura, é
DURAÇÃO. Daí o terceiro degrau:

* **Amplitude para entrar** — :data:`LIMIAR_ENTRA` (-24,0 dBFS). Deixa 11 dB de
  folga sobre o p99 do piso.
* **Duração para entrar** — :data:`ENTRA_S` (120 ms). O pico tem de ficar acima
  do limiar de entrada por 120 ms CONTÍNUOS, ou seja quatro amostras seguidas a
  25 Hz. Um impulso de uma amostra não passa; uma sílaba passa.
* **Amplitude e tempo para sair** — abaixo de :data:`LIMIAR_SAI` (-30,0 dBFS)
  por :data:`SEGURA_S` (0,6 s) contínuos. A pausa entre duas sílabas é bem mais
  curta que isto: é o que separa "a luz acompanha a fala" de "a luz acompanha a
  forma de onda".

Acendimentos falsos nos MESMOS 605 s de sala real, por par (entrada, duração):

========  ======  ======  ======  ======  ======
entrada   0 ms    80 ms   120 ms  160 ms  200 ms
========  ======  ======  ======  ======  ======
-30 dBFS  9       2       1       1       0
-28 dBFS  9       1       1       1       0
-26 dBFS  7       1       0       0       0
-24 dBFS  5       0       0       0       0
-22 dBFS  3       0       0       0       0
========  ======  ======  ======  ======  ======

O par que este módulo usa é **-24 dBFS com 120 ms**.

O par escolhido não está na beirada do zero: os quatro vizinhos dele na grade
(-26/120 ms, -22/120 ms, -24/80 ms, -24/160 ms) também são zero. E **o par
anterior deste módulo, -30/-36 dBFS sem degrau de duração, acendia a luz nove
vezes** nesses mesmos 605 s, deixando-a acesa 7,2 s — 1,2 % do tempo, com
ninguém na sala. Aquele número não era piso medido: era o piso de uma janela de
31,7 s, curta demais para conter um impulso.

**Duas réguas independentes chegaram no mesmo -24 dBFS.** O levantamento da
peça mediu cinco janelas espalhadas por ~25 min e recomendou "por volta de -24
dBFS" pela contagem de cruzamentos; esta grade chegou lá pela contagem de
acendimentos com histerese completa. É o padrão desta casa: duas réguas, uma
resposta.

**O QUE CONTINUA NÃO MEDIDO, e é honesto dizer:** a âncora de CIMA. Ninguém
gerou fala na sala da máquina de teste a esta hora. A escolha de 120 ms sobre 200 ms veio de
um MODELO de fala (sílabas de 160/200/240 ms com pausas de 120 ms, caindo ao
piso entre as sílabas): a 200 ms de duração exigida, sílaba nenhuma de 160 ms acende
a luz em amplitude nenhuma; a 120 ms, uma sílaba de 160 ms acende. O modelo é o
pior caso — fala conectada não cai ao piso dentro de uma palavra —, mas modelo
não é medida. **A palavra final é o ensaio com o usuário**, e é por isso que os
QUATRO valores são parâmetros do construtor, não constantes cravadas no laço.

## A TRAVA DE MORTE — um ``parec`` vazado prende o microfone do usuário

Não é hipótese. Em 03/09, às 00h36, um ``parec`` deste medidor ficou órfão
(``ppid=1``) segurando a fonte do DualSense do usuário em ``RUNNING`` por **39
minutos**, num cgroup que não é unit do Hefesto — um ``systemctl --user stop``
do daemon não o recolheria. Ele foi morto à mão e a fonte voltou a ``IDLE``.

**O que segura o filho é o CANO, e isso foi isolado**, matando o pai com
SIGKILL em quatro desenhos:

===========================  ======================
desenho do ``stdout``        o filho…
===========================  ======================
``/dev/null``, mesma sessão  SOBREVIVE — ``ppid=1``
``/dev/null``, sessão nova   SOBREVIVE — ``ppid=1``
``PIPE``, mesma sessão       morre junto
``PIPE``, sessão nova        morre junto
===========================  ======================

A sessão é irrelevante; o cano é tudo. Com o pai morto, a ponta de leitura
fecha, o próximo write do ``parec`` toma ``SIGPIPE`` e ele cai — e em modo de
pico há write a cada 40 ms, então a janela é curta. **Por isso
:func:`abrir_fluxo` usa ``stdout=subprocess.PIPE`` e mais nada**: mandar essa
saída para arquivo, para ``DEVNULL`` ou para um fd herdado reabre exatamente o
vazamento de 00h36. Há teste que morde isso.

O cano cobre a morte do pai. Ele NÃO cobre um ``parec`` vivo que para de
entregar — esse ficaria de pé, mudo, com o microfone do usuário aberto. Quem cobre é
:data:`MUDEZ_S`: o fluxo que emudece por mais que isso é **fechado**, não só
respondido com ``None``. Soltar o microfone do usuário é obrigação, não zelo.

## A IDENTIDADE — o dono é ESTE arquivo, e a razão é uma junta

Se o nosso próprio medidor contar como ouvinte, a luz acende sozinha e a PEÇA A
mente. Esse defeito **não mora dentro de nenhuma das duas peças**: mora na
junta. As propriedades são constantes daqui (:func:`propriedades_do_medidor`);
o crivo é um só, o da PEÇA A
(:func:`~hefesto_dualsense4unix.integrations.quem_ouve_o_microfone.e_stream_do_hefesto`),
e ele cobre as três marcas abaixo.

Medido em ``pactl list source-outputs`` com o argv de :func:`argv_do_medidor`,
verbatim: ``application.name = "hefesto-medidor-de-nivel"``,
``node.name = "hefesto-medidor-de-nivel"``,
``application.id = "br.dev.hefesto.luz_do_mic"``,
``hefesto.papel = "medidor-de-nivel"``, ``hefesto.controle = <marca do aparelho>`` e
``resample.peaks = "true"`` (até 21/11/2026 a chave era ``hefesto.uniq``, com o endereço).

O crivo da PEÇA A aceita TRÊS marcas, e a ordem não é preferência estética:

1. ``resample.peaks = "true"`` é o **intrínseco**. Um fluxo em modo de pico
   recebe envelope, não áudio — ele estruturalmente não consegue ouvir, seja
   nosso ou de quem for. Sobrevive a qualquer mudança de nome que façamos.
2. ``hefesto.papel = "medidor-de-nivel"`` é o **explícito**.
3. ``application.id`` é o terceiro.

**NÃO se põe ``media.role`` no fluxo.** Medido: com ``media.role=Production`` o
servidor grava ``module-stream-restore.id =
"source-output-by-media-role:production"`` — estado de restauração
COMPARTILHADO com todo fluxo de papel produção, e mexer no volume dele mexeria
no de estranhos. Sem ele o id vira
``source-output-by-application-id:br.dev.hefesto.luz_do_mic``, que é só nosso.

**O QUE ESTE CRIVO NÃO ALCANÇA, e é dívida declarada:** o outro ``parec`` desta
casa. `app/mic_monitor.py:478` (`_abrir_captura`) abre um ``parec`` CRU, que
aparece como ``application.name = "parec"`` — indistinguível do ``parec`` de
qualquer outro programa. Com a janela aberta na aba Status, a PEÇA A vê aquele
fluxo como ouvinte. A cura é de uma linha (acrescentar as mesmas propriedades
ao argv de lá) e o arquivo não é desta peça: fica escrito aqui para ter dono.
~~~~

## dualsense_bt_audio

`src/hefesto_dualsense4unix/integrations/dualsense_bt_audio.py (docstring do módulo)`. O microfone do DualSense por Bluetooth: Opus tunelado em HID.

~~~~text
Microfone do DualSense por BLUETOOTH — Opus tunelado em HID (BT-MIC-01).

Por que este módulo existe
--------------------------
Por USB o microfone do DualSense é um dispositivo de áudio USB comum e o
PipeWire o publica sozinho — é dele que o `app/mic_monitor.py` lê o nível.
Por **Bluetooth não existe fonte de áudio nenhuma**, e a razão não é bug do
BlueZ: o DualSense simplesmente **não implementa A2DP/HFP/HSP**. O SDP dele só
anuncia HID (`0x1124`) e PnP (`0x1200`) — comportamento CORRETO, confirmado
pelo mantenedor do BlueZ (Luiz Von Dentz, bluez/bluez#892: *"Doesn't seem like
it is using A2DP/HFP for audio, so I guess it is transmitted over HID so it
needs a kernel driver that can handle these reports"*). Forçar perfil no BlueZ
(`RegisterProfile`) é fantasia: aquilo registra SDP **local**, não muda o que o
controle fala.

O áudio vai **dentro do HID**, no canal L2CAP de interrupção, como quadros
**Opus**. O `hid-playstation` do kernel não trata esses reports (ele loga
"Unhandled reportID" e segue), então o `hidraw` os entrega intactos — dá para
fazer a ponte inteiramente em espaço de usuário, sem patch de kernel. Este
módulo é essa ponte, e é o primeiro daemon nativo de Linux a fazê-la: as
implementações que existiam do protocolo eram firmware de Pico 2 W
(`awalol/DS5Dongle`, MIT — de onde o protocolo abaixo foi extraído e conferido
byte a byte contra `src/audio.cpp`/`src/main.cpp`/`src/bt.cpp`) e hápticos
(`egormanga/SAxense`).

O protocolo (medido AO VIVO nesta máquina, 2026-07-25, DualSense por BT)
------------------------------------------------------------------------
**Ligar o mic (host → controle).** Output report **0x32**, 142 bytes. O corpo
do 0x32 é uma cadeia TLV de blocos ``[tag|flags][len][valor...]`` — o mesmo
envelope que o `update_state` do DS5Dongle usa para o SetState (tag 0x10) e
que o report 0x39 usa para hápticos (0x12) e alto-falante (0x13/0x16)::

    [0]        = 0x32                 report ID
    [1]        = seq << 4             nibble de sequência (ver "disputa", abaixo)
    [2]        = 0x11 | 0x80          tag 0x11 = AudioControl, bit7 = bloco presente
    [3]        = 1                    tamanho do valor do bloco
    [4]        = 0b011 liga / 0b010 desliga     ← o bit que destrava o mic por BT
    [5..137]   = 0
    [138..141] = CRC-32 little-endian, seed 0xA2 (header HIDP DATA|OUTPUT)

**Ouvir o mic (controle → host).** Input report **0x31**, os mesmos 78 bytes de
sempre. O byte ``[1]`` é seq+flags: bit0 = o pacote traz estado de input
(sticks/botões/IMU), **bit1 = o pacote traz ÁUDIO**. Os dois são exclusivos —
não cabem juntos em 78 bytes, e o firmware alterna::

    [0]      = 0x31
    [1] & 2  = pacote de ÁUDIO (se 0, é o report de input normal do kernel)
    [3..73]  = 71 bytes de Opus: mono, 48 kHz, quadro de 10 ms (480 amostras)
    [74..77] = CRC-32 little-endian, seed 0xA1 (o `PS_INPUT_CRC32_SEED`)

O CRC é o MESMO utilitário que o espelho de motion já usa: `bt_crc32` de
`core/ds_output_report.py`, com `BT_INPUT_CRC_SEED`/`BT_CRC_SEED`. Nada de
reimplementar tabela de CRC aqui.

A disputa do contador de sequência (o risco real de integração)
---------------------------------------------------------------
O `hid-playstation` mantém `ds->output_seq` e o rotaciona a cada report **0x31**
que ELE escreve (rumble, lightbar, gatilhos). Nós escrevemos **0x32**. Essa é a
mitigação de verdade e é estrutural, não sorte: *são report IDs diferentes* —
nunca montamos, tocamos ou renumeramos um 0x31, então o kernel continua dono
absoluto do fluxo dele e o nosso contador vive só neste processo.

Sobra a pergunta de se o FIRMWARE mantém um contador único para os dois IDs. A
evidência diz que não importa: o SDL manda 0 fixo em todo report BT desde
sempre e o controle aceita; e na medição ao vivo desta implementação os nossos
0x32 (seq 1 e 2) foram aceitos com o `hid-playstation` escrevendo 0x31 no mesmo
link, sem perder um único report de input. A segunda linha de defesa é a
PARCIMÔNIA: escrevemos 0x32 só na borda (ligar, desligar, e o re-arme quando o
fluxo de áudio morre) — nunca em regime. Um punhado de writes por sessão não
tem como esfomear o fluxo do kernel, mesmo no pior caso.

O preço do mic: ele divide a banda do rádio com o input
--------------------------------------------------------
Medido ao vivo (2026-07-25, A/B no mesmo controle, 3 s por janela)::

    mic DESLIGADO : input 260.4 Hz   audio   0.0 Hz   total 260.4 Hz
    mic LIGADO    : input 170.5 Hz   audio 106.2 Hz   total 276.7 Hz
    desligado again: input 274.3 Hz  audio   0.0 Hz   total 274.6 Hz

O TOTAL de pacotes por segundo é praticamente o mesmo: o áudio não abre um
canal novo, ele ocupa lugar na mesma fila. Ligar o mic custa ~35% dos reports
de input. 170 Hz segue muito acima do poll de 60 Hz do daemon (jogar não
piora), mas o espelho de motion entrega menos janelas de
gyro enquanto o mic está no ar. Por isso a ponte é sempre um gesto explícito da
usuária, nunca algo que sobe sozinho: quem usa gyro aiming precisa saber que
está trocando uma coisa pela outra. E a recuperação é total no desligar (a
terceira linha da medição), o que confirma que o efeito é de banda e não um
estado que fica preso no firmware.

**E DESDE 06/09/2026 ESSE PREÇO SÓ SE PAGA COM ALGUÉM OUVINDO**
(ONDA5-MIC-VIRTUAL-02). Até aqui `iniciar()` mandava o 0x32 de LIGAR
incondicionalmente, e o controle transmitia áudio o tempo todo — ouvido ou não.
Agora o pedido SEGUE o estado da source: `RUNNING` (tem app gravando) liga,
qualquer outro desliga. É a mesma coisa que o canal do CABO faz de graça — ele
nasce `SUSPENDED`, publicado e sem capturar nada —, e era essa assimetria que
obrigava o subsystem a negar o CANAL para evitar a CAPTURA. Ver
:meth:`PonteMicBluetooth._talvez_seguir_a_source`.

O NOME DO NÓ MUDOU, E O DEFEITO ERA O NOME (06/09/2026)
--------------------------------------------------------
A ponte publicava ``hefesto_dualsense_bt_<hex6>`` — o TRANSPORTE no nome do
microfone. Troque o cabo pelo rádio e o microfone daquele controle mudava de
nome; um app que fixou o device o perdia. A ponte agora publica o canal por
controle, ``hefesto_mic_<marca>``, pelo dono dele
(:mod:`integrations.canal_do_microfone`) e pela MESMA
:meth:`SourceVirtualPipeWire.escrever` por onde o cabo entrega o PCM dele: um
nó, uma entrada, dois transportes. O nome antigo continua sendo o caminho de
volta para controle sem ``HID_UNIQ`` — ver
:meth:`PonteMicBluetooth._abrir_o_canal_por_controle`.

RESOLVIDO — o gating NÃO era do firmware (BT-MIC-GATING-01, fechado em 10/09/2026)
-----------------------------------------------------------------------------------
**A CAUSA É O `hid-playstation`, e o título desta seção estava errado desde
agosto.** O bit `MicMuted` não oscila porque o firmware reage ao mic ativo: ele
oscila porque **o driver o manda mutar e desmutar**, dezenas de vezes por
segundo, a partir de bordas que ele inventa lendo áudio como botão.

O elo que faltava: um quadro de microfone chega com o **mesmo `reportID`
`0x31`, o mesmo tamanho de 78 bytes e CRC-32 válido** que um report de estado.
Só o bit 1 do byte 1 os separa — e o driver não o consulta
(`assets/dkms/hid-playstation/hid-playstation.c`, o ramo `BUS_BLUETOOTH`).
Então `ds_report->buttons[2]` cai sobre payload Opus, o bit
`DS_BUTTONS2_MIC_MUTE` oscila com ele, e na borda de subida o driver inverte
`ds->mic_muted` e escreve `POWER_SAVE_CONTROL_MIC_MUTE`.

Isso explica, de uma vez, tudo o que esta seção mediu e não sabia juntar:

* **por que só acontece com o mic no ar** — só aí existem quadros de áudio;
* **por que ~100 transições em 6 s e ZERO sem o `0x32`** — é a taxa de bordas
  falsas no payload Opus, e sem mic não há payload;
* **por que os quadros com `MicMuted=True` vêm silenciosos** — o microfone
  está REALMENTE mutado nesses instantes, pelo driver;
* **por que nenhuma das três tentativas resolveu** (bloco AudioControl
  completo, `MicSelect`, `SetState`): as três mexiam no que MANDÁVAMOS, e o
  escritor era outro.

**E O «PRINCIPAL SUSPEITO NÃO TESTADO» REGISTRADO AQUI ESTAVA ERRADO.** A
suspeita era o nosso próprio daemon escrevendo `common[9]` a 60 Hz. Não era: o
`dualsense_output_worker` do driver **não é periódico** — é `work_struct`, e só
a rota do botão MUTE o agenda por rádio. O A/B que esta seção pedia (medir com
o daemon parado) teria dado o mesmo resultado e mandado a próxima pessoa para o
lugar errado.

**A CURA está INSTALADA E MEDIDA** (MIC-NAO-E-BOTAO-01, `patch/0003` do fonte
DKMS desta árvore, entregue pelo `install.sh`): o módulo foi carregado em
10/09/2026 e os dois sintomas sumiram. A régua é
`tests/unit/test_o_quadro_do_microfone_nao_e_botao.py`,
e a régua trava as duas metades no MESMO bit — porque a metade em Python já fazia a
guarda certa desde 16/08/2026 (`core/physical_report_reader.INPUT_FLAG_AUDIO`,
do PS-PRESO-01). **A casa sabia a resposta numa linguagem e a esquecia na
outra.**

**O NÚMERO CAIU, e é isto que fecha a seção.** Com o módulo curado carregado, e
o mesmo instrumento na mesma duração::

    ANTES   1231 permanências do bit MicMuted, mediana 6,0 ms, p95 27,0 ms
            (o contador de bordas do daemon subindo ~28/s, sozinho)
    DEPOIS  UMA permanência — o bit PARADO por 152 s, zero bordas no journal

Com o microfone no ar e alguém falando, o veredito foi que o controle não enlouqueceu
e o microfone não desligou.
O que restava provar era a queda do número, e a queda caiu.

O que a seção media, e continua valendo como medição  # (noqa-acento: verbo/citação)
-----------------------------------------------------
O microfone FUNCIONA (áudio real, decodificado, gravável), mas com o mic no ar
o firmware declara `MicMuted` (byte 55, bit 2) numa fração grande dos reports
de input, e os quadros de áudio dessa fração vêm silenciosos. Medido nesta
máquina, 6 s por janela::

    MicMuted=False : 405 quadros,  97% não-silenciosos, pico médio 9.1, máx 255
    MicMuted=True  : 767 quadros,  17% não-silenciosos, pico médio 1.1, máx  14

Ou seja: o flag é REAL e o áudio o segue. **O ciclo de trabalho publicado antes
aqui caducou em 07/08/2026** (medido com um desmutador acidental rodando por
baixo — ver ``docs/data/caducos.csv`` e o estudo de 03/08/2026 em
o estudo «a-noite-em-que-o-microfone-do-bluetooth-voltou» de 03/08/2026).
Ainda não há substituto medido; o que fica é a ausência declarada, não um
número novo.

O que já está PROVADO sobre ele:

* **A causa é o nosso próprio pedido de mic**, não um estado prévio. Sem o
  0x32 o flag é estável em False (1183 reports, ZERO transições); com ele,
  ~100 transições em 6 s; ao desligar, volta a False e fica. É uma reação do
  firmware ao mic ativo, não o botão físico de mute (nenhum humano alterna
  20 vezes por segundo).
* **Não é falta de "sustentação" do bloco AudioControl.** Refutado por medição:
  bloco completo (`0b01111111`, len 6, com volumes, buffer e o `packetCounter`
  avançando como no DS5Dongle) a 100 Hz — um bloco por quadro de áudio, a
  cadência exata da referência — deixa o MUDO em 60% contra 68% da borda
  simples. Marginal, e ao custo de 598 escritas contra UMA.
* **Não é o caminho do microfone.** `MicSelect` interno / auto / externo,
  fixado por bloco SetState (tag 0x10) com `MuteControl` zerado e
  `AllowAudioMute`, dá 56% / 59% / 69% de MUDO. Nenhum resolve.

Por isso o código mantém a borda simples (UMA escrita): as alternativas custam
centenas de escritas por segundo disputando o link com o `hid-playstation` e
não compram o problema de volta.

**O «principal suspeito» que esta seção nomeava CAIU em 10/09/2026**, e a
frase fica registrada porque a frase custou uma hipótese: *"existe um SEGUNDO
escritor de 0x31 neste device — o próprio daemon do hefesto, que emite output
report a 60 Hz"*. O segundo escritor existe, mas não é o nosso daemon: é o
**kernel**, e ele escreve na borda falsa do botão de mudo. Ver o topo desta
seção.

Enquanto isso, a `EstatisticaMic` expõe `mudo_pct` e o `mic bt` o imprime: dá
para medir a anomalia em um comando, com e sem daemon, sem instrumentar nada.

Invariantes (as mesmas do `app/mic_monitor.py`, pagas com os mesmos incidentes)
-------------------------------------------------------------------------------
* **Nada de busy-loop: o áudio é o relógio.** A thread da ponte fica BLOQUEADA
  num `select`+`read` do hidraw. Cada quadro de 10 ms chega quando o rádio o
  entrega; não existe laço de espera ativa em lugar nenhum (foi um laço desses
  que fez os 104% de CPU da v3.8.1).
* **Nada de subprocess na thread GTK.** `pactl` só roda no start/stop da ponte,
  na thread de quem chamou (CLI/daemon), nunca na interface.
* **Ausência é resposta.** Sem `libopus`, sem `pactl`, sem controle em BT, sem
  fd do hidraw ⇒ `disponivel()` é False e nada sobe. NUNCA publicamos uma
  source que só emitiria silêncio: um microfone falso é pior que microfone
  nenhum — é a mesma regra do medidor que prefere sumir a fingir zero.
* **Escrita de PCM NUNCA bloqueia.** O fifo do PipeWire é escrito em
  O_NONBLOCK e o quadro é DESCARTADO em EAGAIN. Bloquear ali penduraria a
  leitura do hidraw e estouraria a fila do kernel — em áudio ao vivo, atrasar
  é pior que perder.
~~~~

## external_mask

`src/hefesto_dualsense4unix/daemon/subsystems/external_mask.py (docstring do módulo)`. A máscara por aparelho: como cada controle aparece nos jogos.

~~~~text
Máscara por APARELHO — de CADA controle, externo ou DualSense (MÁSCARA-01/E1).

*"Como este controle deve aparecer nos jogos?"* — a escolha é de CADA controle,
e desde 08/09/2026 a escolha mora no **perfil**.

Este módulo é **o registro e a regra de herança**: onde a escolha mora enquanto
o daemon roda, como a escolha sobrevive ao reboot, o que a escolha NÃO promete, e — desde
15/08/2026 — qual máscara um jogador recebe quando não escolheu nenhuma. Ele não
adota externo, não cria gamepad virtual, não esconde ninguém do jogo e não
desenha tela — isso é a `E2`/`E3`/`E4` da MÁSCARA-01 e a `E3` da
LUGAR-À-MESA-01, que o usuário autorizou **depois** desta.

O DONO DA MÁSCARA É O PERFIL — DESDE 08/09/2026
------------------------------------------------

**NOTA DATADA — 08/09/2026 (MASCARA-NO-PERFIL-01).** A pergunta foi se a máscara
por controle entra no perfil, junto com luz, gatilho, vibração, som, mic e
sensores, ou fica da máquina; a resposta de produto foi sim. O
campo é ``profiles.schema.ControllerOverrides.mascara``, e quem o escreve aqui é
``profiles.manager.apply_controller_mascaras``, a cada ativação de perfil.

**FATO SUBSTITUÍDO.** O cabeçalho deste módulo dizia que *"a escolha é do
aparelho, não da configuração de jogo"* e que a escolha não podia morar no perfil
porque *"cada troca automática de perfil — cada alt-tab — faria o controle sumir
e voltar no meio da partida"*. A primeira metade caiu por decisão de produto; a
segunda **continua medida e não some**: trocar a máscara derruba e recria o
vpad. O que a torna suportável é que ninguém repinta quem não mudou —
``apply_controller_mascaras`` escreve peça a peça e :func:`vpad_ficou_para_tras`
compara antes de derrubar, então um perfil que repete a máscara de um jogador
não o faz sumir. A sprint que fechou a porta velha é
a sprint `MASCARA-01`
(seção *"Onde a máscara mora"*), e o que valia lá vale só até esta nota.

**O QUE ESTE REGISTRO É AGORA: um CACHE do perfil ativo, não o dono.** Ele
continua existindo por uma razão medida, e não por inércia — ``mascara_efetiva``
é consultada na criação de todo vpad **e no tique do co-op**, que compara para
decidir recriar; ler o perfil do disco ali seria a tempestade de syscalls que o
``gamepad._motores_do_perfil_ativo`` já pagou uma vez. Quem grava o gesto do usuário
(``gamepad.mask.set``) escreve nos DOIS: no perfil ativo, que é o dono, e aqui,
para valer agora.

A CONSEQUÊNCIA PARA QUEM LER ESTE ARQUIVO NO DISCO: uma entrada de
``controller_masks.json`` que o perfil ativo não repita **não sobrevive à
próxima ativação** — a entrada é apagada por :meth:`ExternalMaskRegistry.manter_somente`,
e aquele controle volta ao padrão. Não é escolha perdida, e não é dado a
defender. Apagar o arquivo com o daemon parado também não muda máscara nenhuma
de quem o perfil declara: a próxima ativação o reescreve.

**PERFIL CALADO DEVOLVE AO PADRÃO — DECISÃO, 09/09/2026.** A pergunta
aberta na entrega de 08/09 era se um perfil que não fala de máscara devolve todo
mundo ao padrão ou deixa cada um como está; a resposta de produto: o padrão é o
DualSense padrão do Hefesto. Nesta seção — e só nesta — ``None`` no perfil não é
*"sem opinião"*: é *"volte ao padrão"*. O padrão é o degrau de baixo desta
ordem, ou seja o ``mode.gamepad_flavor`` do perfil e, na falta dele, o
``DaemonConfig.gamepad_flavor``, que de fábrica é ``dualsense``.

DE QUEM É A MÁSCARA — DO JOGADOR, DESDE 15/08/2026
---------------------------------------------------

**NOTA DATADA — 15/08/2026 (MÁSCARA-POR-JOGADOR-01).** Até aqui este registro
não tinha chamador nenhum em ``src/``, e a razão estava escrita em
``profiles/schema.py``: *"``mode`` e a máscara do gamepad são da SESSÃO, não da
peça"* (decisão, 10/08/2026). **A decisão de 15/08/2026 reescreveu essa frase em 15/08/2026**:
vale só para o ``mode``. A máscara passa a ser **do jogador**, com a máscara do
jogo como **padrão herdado** — quem não escolheu nada segue o jogo, exatamente
como um campo em branco de ``ControllerOverrides`` herda a seção global.

A medição que separou os dois casos (documento
a sprint `MASCARA-POR-JOGADOR-01`): o ``mode`` é
estado do PROCESSO — existe um só e duas unidades pedindo modos diferentes não
têm resposta. A máscara **já tem um lugar por jogador**: o co-op cria um gamepad
virtual por controle e cada um carrega o próprio ``flavor``.

**A chave serve ao DualSense também, e sempre serviu.** O módulo nasceu para os
externos, mas :meth:`ExternalMaskRegistry._key` delega a
``ExternalIdentityRegistry._canonical``, que canoniza **qualquer** MAC de
hardware; e ``core.evdev_reader.discover_dualsense_evdevs`` — a função que o
co-op usa para achar cada jogador — já devolve exatamente esse MAC normalizado.
Nada precisou mudar no armazenamento: o que mudou foi **quem pergunta**.

QUEM PERGUNTA, E UMA VEZ SÓ
---------------------------

:func:`mascara_efetiva` é consultada uma vez na criação de todo gamepad
virtual, por ``virtual_pad.make_virtual_pad``, e no laço de recriação do co-op
(:func:`vpad_ficou_para_tras`). Os construtores (``UinputGamepad.for_flavor`` e
``UhidDualSense.for_flavor``) vestem a chave que recebem e não releem o registro
(A-MASCARA-DO-PAD-SE-DECIDE-SO-NA-FABRICA-01, 10/10/2026). A ``identity`` que a chave
precisa chega do ``gamepad.py`` (o primário) e do ``coop.py`` (cada jogador), e a
escolha do usuário é gravada pela rota ``gamepad.mask.set``.

**Por que a fábrica resolve ANTES de escolher o backend:** o gate do
``_try_uhid`` usa a máscara que recebe. Se ele recebesse a do JOGO, um jogador
que escolheu ``dualsense`` numa sessão ``xbox`` teria o uhid vetado e cairia no
``uinput`` com máscara DualSense — que é o par degradado onde a vibração do jogo
morre (VPAD-05/SPRINT-GAME-RUMBLE-01).

RISCO NÃO MEDIDO — CONTROLES HETEROGÊNEOS NA MESMA SESSÃO
----------------------------------------------------------

**NINGUÉM MEDIU** se um jogo aceita dois vpads com máscaras diferentes ao mesmo
tempo (dois vistos como Xbox 360 e dois como DualSense). É plausível que o jogo
enxergue os quatro sem reclamar — são quatro devices distintos, como sempre
foram —, e é igualmente plausível que a camada de entrada dele (Steam Input, o
``gamecontrollerdb`` da SDL, ou um motor que escolhe UM esquema de prompts para
a partida inteira) troque prompts, embaralhe a ordem dos jogadores ou ignore o
que destoa. **Não prometa que funciona.**

O que mediria, e cabe numa sessão com a mesa cheia: quatro controles, um jogo
com Steam Input aberto, P1 em ``dualsense`` e P2 em ``xbox`` — e então olhar
três coisas, nesta ordem: (1) os quatro jogadores continuam existindo no jogo;
(2) os prompts de cada um saem na máscara dele, e não na do P1; (3) o rumble
chega nos quatro. Qualquer resposta "não" transforma a escolha por jogador num
recurso com aviso na tela, não num defeito a caçar no nosso lado.

O ARQUIVO É PRÓPRIO, E NÃO É UM BUMP DO ``controllers.json``
-----------------------------------------------------------

*(Continua valendo para ONDE o cache mora — o que mudou em 08/09/2026 é quem
manda nele, e está na nota acima.)*

A sprint de 25/07 pedia *"registro de identidade, no mesmo arquivo que já guarda
a ordem de preferência, com versão de esquema nova"*. Isso **caducou em
07/08/2026** — ver a nota datada na própria sprint. Quatro fatos MEDIDOS na
árvore fecham aquela porta, e os quatro estão registrados na
``REGRA-NAO-REGISTRO-01``:

1. ``identity.load`` (``identity.py:1639``) DESCARTA a fila inteira quando a
   versão do arquivo difere — um bump renumeraria o ensaio;
2. ``identity._save_locked`` só aproveita as entradas do outro lado quando
   ``bruto.get("version") == CONTROLLERS_SCHEMA_VERSION`` (``:2170-2174``): o
   primeiro save de DualSense depois de um bump APAGARIA a fila dos externos;
3. ``payload: dict[str, Any] = {}`` é montado do zero (``identity.py:1537``) —
   chave nova de topo escrita pelo lado externo morre no primeiro save do outro;
4. ``merged_order_payload`` devolve exatamente ``{addr, kind, rank}``
   (``:555``) e ``order_entries`` descarta ``kind`` desconhecido (``:521``) —
   campo novo POR ENTRADA morre nos dois escritores.

Logo: **arquivo próprio** (:data:`_MASKS_FILE`) em ``config_dir()``, com
**versão própria** (:data:`MASKS_SCHEMA_VERSION`), chaveado pela identidade que
:func:`~...external_identity.identity_for_entry` já carimba. Sem bump, sem
migração, sem renumerar ninguém.

E a lição do item 3 é aplicada a ESTE arquivo, contra nós mesmos: o save é
read-modify-write e **preserva o que não entende** (chaves de topo e campos por
entrada que uma versão futura tenha escrito). Um arquivo cuja ``version`` não
seja a nossa não é lido **nem sobrescrito** — recusar a gravar é mais barato que
destruir a escolha de alguém.

O QUE ESTE REGISTRO NÃO PROMETE — os dois limites, GRAU MEDIDO
--------------------------------------------------------------

1. **Identidade volátil não atravessa a sessão.** ``dev:<instância HID>``,
   ``path:<node>`` e o endereço SINTETIZADO pelo ``usb_probe_degrade``
   (``02`` + VID + PID + bus) não identificam aparelho nenhum — ver
   ``external_identity._canonical`` (``:415-431``) e o MODO-01. Máscara
   pendurada ali vale na sessão e **não vai ao disco**: persistir seria gravar
   uma escolha em cima de uma chave que dois aparelhos diferentes podem
   dividir (CLONE-01).
2. **Máscara é por ROSTO, não por grupo.** A ``REGRA-NAO-REGISTRO-01``
   compartilha **rank**, nunca identidade: os dois endereços de hardware do
   8BitDo dividem um lugar na fila e continuam sendo duas chaves. Máscara posta
   num rosto **não vale no outro**. É o mesmo limite que aquela sprint declara
   para ``Profile.controllers`` (item 5 de *"O que esta sprint NÃO resolve"*), e
   a extensão natural — o lookup consultar os outros rostos do grupo — está
   deliberadamente fora deste desenho.

VALOR INVÁLIDO NUNCA VIRA XBOX
------------------------------

:func:`normalizar_mascara` é ESTRITA de propósito: devolve ``None`` para o que
não reconhece, em vez de cair no ``DEFAULT_FLAVOR``. O normalizador tolerante
(``uinput_gamepad.normalize_flavor``, que aceita sinônimos de CLI/IPC e cai em
``"xbox"``) é o certo para a linha de comando e o errado aqui: esta casa já
pagou o ``or "xbox"`` do editor de perfis, que transformava *"sem opinião"* em
*"exige Xbox"* e apagava giroscópio e touchpad no jogo do usuário sem que ninguém
pedisse (ESCOLHA-DO-USUARIO-VENCE-01, E1). O catálogo de máscaras válidas é o
``FLAVORS`` do vpad — fonte única, para que uma máscara nova não precise ser
declarada em dois lugares.
~~~~

## O `mic_button_loop` (`daemon/subsystems/hotkey.py`), 06/12/2026

`src/hefesto_dualsense4unix/daemon/subsystems/hotkey.py` (`mic_button_loop`). A docstring virou contrato na leva da otimização (fundo-05, a fila sem prazo); o texto de antes, sem corte:

~~~~text
Consome `MIC_DA_MESA` e ELEGE o microfone do controle que apertou.

MIC-DA-MESA-ELEICAO-01 (01/09/2026) — ESTE LAÇO MUDOU DE DONO E DE EIXO.

Decisão de produto: apertar o botão físico do microfone e vê-lo acender
significa querer o canal de áudio do microfone no controle. Um botão de
silenciar que mexe nos dois canais de áudio é confuso e
ruim.

O QUE SAIU, e as três medições que mandaram sair:

(a) **`audio.toggle_default_source_mute`.** Ele opera em
    `@DEFAULT_AUDIO_SOURCE@` — GLOBAL, sem `uniq` — e muta o microfone de
    quem quer que seja o padrão. Isso é o oposto do gesto do usuário, que é
    *escolher* um canal, não silenciar dois.

(b) **A guarda `fonte_padrao_e_o_controle`.** A guarda pergunta por SUBSTRING
    "dualsense" (guarda hoje removida), logo responde *"a fonte
    padrão é ALGUM DualSense"* e nunca *"é ESTE"* — numa mesa de quatro os
    quatro respondem `True`. E está escrita **de costas para o gesto
    novo**: só deixava agir quando a fonte padrão JÁ era o controle, que é
    exatamente o caso em que eleger não teria efeito nenhum.
    O que a guarda protegia (BT-E-VPAD-01: o botão do controle não pode mutar
    aparelho de terceiro) continua protegido **por construção** — o gesto
    novo não muta nada, ele elege.

(c) **O `BUTTON_DOWN`.** O botão do mic não chega lá: o `hid-playstation`
    CONSOME a borda e a borda não vira evdev. E o `BUTTON_DOWN` não carrega
    `uniq`, então o Jogador 2 apertando elegeria o Jogador 1. A borda com
    endereço vem de `daemon/subsystems/mic_da_mesa.py`.

O QUE FICOU: `mic_button_toggles_system` continua sendo o interruptor de
*"o botão é nosso"*, consultado A CADA borda (e não no boot), para que a
seção `mic` do perfil valha no próximo toque sem restart. Desligado, não
elegemos nada e o kernel segue dono do mudo e da luz.

E O LED SÓ ACENDE — E SÓ APAGA — DEPOIS DA RELEITURA.
`set_mic_led(..., uniq=)` é chamado com o resultado CONFERIDO, nunca com o
que mandamos, nos DOIS sentidos. Um LED pintado da escrita seria a mentira
de segunda geração: o plástico dizendo "estou no ar" sobre um nó que o
WirePlumber já desfez. E um LED apagado da INTENÇÃO é a mesma mentira ao
contrário — foi o que acontecia na devolução recusada, com o canal
continuando a ser o do controle e a luz caindo assim mesmo.

O sossego e a carência não estão aqui: eles moram no laço das bordas, que
é onde a borda nasce. Duas réguas sobre o mesmo estado é o defeito que esta
casa já pagou onze vezes.

~~~~

## bt_mic

`src/hefesto_dualsense4unix/daemon/subsystems/bt_mic.py (docstring do módulo)`. O canal de captura de cada DualSense por Bluetooth, como subsystem.

~~~~text
Subsystem: o canal de captura de CADA DualSense por Bluetooth (BT-MIC-01).

Embrulha `integrations/dualsense_bt_audio.py` no contrato `Subsystem` do
daemon (`start`/`stop`/`is_enabled`). É fino de propósito — toda a lógica de
protocolo, Opus e PipeWire mora no módulo de integração, que roda igual pelo
CLI (`mic bt`), pela GUI ou por aqui.

AS DUAS TRAVAS, LIDAS ANTES DE MEXER (CANAL-POR-CONTROLE-01, 03/09/2026)
------------------------------------------------------------------------
Decisão de produto: com quatro controles, cada um dos quatro tem o próprio canal
de entrada.

Medido com os dois controles na mesa: existia **UM** canal, o do cabo.
O do rádio não publicava fonte nenhuma, e quem recusava eram duas travas
NOSSAS. A §2 da sprint manda achar o que cada uma protegia antes de tocá-las,
e a leitura é esta:

=====================  =========================  =============================
trava                  de onde veio               o que protegia
=====================  =========================  =============================
`habilitado_por_env`   `42213029`, 25/07/2026     privacidade + banda do rádio
`uniqs_declarados`     `598aa5a3`, 23/08/2026,    a mesma razão, mais o «por
                       QUATRO-MICROFONES-01/E1    controle» do pedido. Não é
                       (pedido de produto: um     precaução nossa: é o
                       mic por controle)          INTERRUPTOR do usuário
=====================  =========================  =============================

**As duas são a MESMA razão em duas roupas**, e a razão está escrita abaixo: a
ponte é um gesto explícito.

**A PERGUNTA QUE A §2 OBRIGA** — *"por que o cabo não precisa da mesma
proteção?"* — foi medida em 03/09/2026, com o controle do cabo na mesa::

    600  alsa_input...DualSense_Wireless_Controller-00.iec958-stereo  SUSPENDED

O canal do cabo **existe e está SUSPENDED**: publicado, e sem capturar nada
enquanto ninguém o abre. Ele não paga privacidade nem banda por existir.

**A ponte do rádio NÃO SABIA FAZER ISSO — e passou a saber em 06/09/2026**
(ONDA5-MIC-VIRTUAL-02). Aqui estava escrito, no presente, que
`PonteMicBluetooth.iniciar()` manda o `0x32` de LIGAR incondicionalmente e o
controle transmite áudio o tempo todo, ouvido ou não. Era verdade e deixou de
ser: o pedido agora SEGUE o estado da source — `RUNNING` (tem app gravando)
liga, qualquer outro desliga —, que é a mesma coisa que o cabo faz de graça.
Medido no ensaio no mesmo dia: sem ouvinte `SUSPENDED`, com um `parec`
gravando `RUNNING`, e `IDLE` depois que ele sai (`integrations/
dualsense_bt_audio.ESTADO_COM_OUVINTE`).

**Logo a trava protegia a coisa certa pela alavanca errada** — a trava negava o
CANAL para evitar a CAPTURA, e o cabo prova que os dois são separáveis. É
exatamente a distinção que a sprint faz: *"perder o padrão não é perder o
canal"*. **Hoje a distinção é do PRODUTO, e não só do argumento:** o canal do
rádio pode existir sem capturar, como o do cabo.

**Então a trava NÃO SAI: a trava vira automática, e o critério explícito é o do
cabo — PROCURA.** A ponte sobe para o controle cujo canal alguém está tentando
usar, e o gesto que diz isso já existe e já é do usuário: o botão do microfone, que
desde 01/09 quer dizer *"eu falo por este controle"*
(`integrations/eleicao_de_microfone.py`). A exigência que MORRE é a de declarar
cada `uniq` à mão no `maquina.json` antes que ele possa ter canal.

**O que isso muda em quem chama:** `is_enabled` passa a ser sempre `True` — o
supervisor tem de estar de pé para atender o primeiro toque, e de pé ele não
captura nada: sem pedido e sem declaração, `alvos()` devolve `[]`, nenhuma
ponte sobe, nenhum `0x32` é escrito e a libopus nem é importada. O custo em
repouso é uma varredura de sysfs a cada `RECONCILIA_S`.

**ELE SOBE SOZINHO DESDE 17/09/2026, E A RAZÃO DE NÃO SUBIR CADUCOU.** Aqui
estava escrito, no presente, *"por que ele não sobe SOZINHO, e a razão continua
de pé"* — privacidade e banda, as duas abaixo. **O usuário revogou as duas em
25/08/2026, por escrito**, em `docs/data/decisoes-de-produto.csv`: a id 37
(D-AUDIO-E-GIRO-NASCEM-LIGADOS) e a id 38 (D-O-MIC-LIGADO-VALE-NO-RADIO), esta
com o pedido do usuário: ligado sempre, nos dois transportes, com a tela dizendo
o preço; o que caduca é o padrão desligado. A decisão nunca foi implementada,
e em 17/09/2026 o usuário pediu a mesma coisa pela TERCEIRA vez: o microfone
seguia mudo por padrão, era preciso lembrar de clicar no ícone para ativá-lo e
ser reconhecido, e o pedido é que ele já nasça ativado.

**O QUE MUDOU, E O QUE NÃO MUDOU.** Quem diz a palavra na CHEGADA do controle é
`daemon/subsystems/hotkey.nascer_no_ar`, chamado pelo gancho de conexão
(`daemon/connection.nascer_o_microfone_ao_conectar`) — NASCE-LIGADO-MIC-01.
Nada aqui virou persistência: as portas de saída do latch continuam todas de
pé, quem sai da mesa perde o pedido e a palavra, e nada volta do disco. O que
mudou é que a chegada volta a dizer a palavra — e é por isso que o usuário não
clicava uma vez, clicava *toda vez*.

**E O SILÊNCIO DO USUÁRIO CONTINUA VENCENDO.** O nascimento recua diante das duas
formas de o usuário ter pedido para calar: o mudo daquele controle no `maquina.json`
(a `ProfileManager.o_controle_pede_silencio`, O-MUDO-E-DO-CONTROLE-01) e o bit
do mudo já aceso no aparelho.
Sem isso a SOM-MIC-REPLUG-01 — *"o silêncio que o produto promete e não
entrega"* — voltaria pela porta da frente.

**AS DUAS RAZÕES QUE O USUÁRIO REVOGOU FICAM ESCRITAS**, porque a segunda continua
sendo a CONTA que diz quantos microfones cabem numa mesa, e porque apagá-las
deixaria a próxima pessoa sem saber que o padrão desligado já foi política:

1. **Privacidade.** Era: *"um microfone que liga sozinho quando o daemon sobe é
   inaceitável, por melhor que seja a intenção"*. Revogada por quem usa — e o que
   sobrou da preocupação é o recuo diante do silêncio pedido, acima.
2. **Banda do rádio.** Medido ao vivo (2026-07-25, DualSense por BT nesta
   máquina): com o mic desligado o controle entrega ~260 reports de input/s;
   com o mic ligado a MESMA banda passa a carregar ~106 quadros de áudio/s e
   os reports de input caem para ~170/s. O total de pacotes fica igual — o
   áudio não é de graça, ele divide o link. É por isso que a conta é POR
   ADAPTADOR, e é a conta que diz quantos microfones cabem numa mesa.

   NOTA DATADA — 22/08/2026, decisão de produto. Aqui estava escrito que *"quem usa
   gyro aiming perde resolução de integração (o espelho de motion mira
   250 Hz)"*. **Aquilo comparava réguas de transportes diferentes** e a
   remedição de 11/08/2026 o derrubou: 250 Hz é a taxa NATIVA DO CABO, e no
   rádio o físico nunca teve taxa — entrega em RAJADA, medida "entre ~55 e
   ~392 Hz" com o mic DESLIGADO, p95 de intervalo em 187 ms
   (`core/physical_report_reader.py`, "A taxa do rádio é RAJADA"). Um número
   que oscila 55 a 392 não perde resolução por passar a valer 170 de média: a
   premissa da frase não existia. A frase é a armadilha nº 1 desta casa — medir
   contra a régua errada produz alarme convincente e falso.

   O que fica: o microfone **não é trade-off contra giroscópio**. O alvo da régua,
   textual em 22/08, é *"a mesma experiência do controle da Sony como se
   tivesse jogando no PS5"* — lá tudo funciona junto, e a conta de três
   adaptadores diz que aqui também cabe. O que continua verdadeiro é a conta
   do link, e a conta é o que o orçamento da mesa mede.

POR CONTROLE, E POR QUE UM `bool` NÃO SERVE (QUATRO-MICROFONES-01, 22/08/2026)
------------------------------------------------------------------------------

Até 22/08 o gate era `DaemonConfig.bt_mic_enabled: bool` — **um** campo, lido
por três lugares e escrito por nenhum. A decisão de produto é por
controle: um interruptor por card, quatro independentes ao mesmo tempo.

**Um `bool` não sustenta quatro independentes** — ele só sabe dizer "todos" ou
"nenhum", e o ensaio tem quatro DualSense em três adaptadores. Somar um `bool`
por controle no `DaemonConfig` também não serve: o `DaemonConfig` é config de
PROCESSO, e o número de controles muda por hotplug, no meio da sessão.

O que substituiu: **um CONJUNTO de `uniq` ligados**, e a ausência é o desligado.
Três razões, e a terceira é a que fecha a escolha:

* a chave é o `uniq` — endereço de hardware, doze hex — porque ele é o que
  sobrevive a hotplug, a renumeração de jogador e à troca do nó `hidrawN`. O
  número de jogador não sobrevive a nenhum dos três;
* **eram DOIS conjuntos desde 18/09/2026**, e o segundo é o que a inversão
  pediu: `bt_mic_uniqs` (quem o usuário ligou) e `bt_mic_recusados` (quem o usuário
  desligou). Até aqui havia um só, e o comentário nesta linha dizia que um
  `false` gravado *"é um valor de catálogo para o silêncio, e é por essa porta
  que o default entra disfarçado de escolha do usuário"*. Isso valia com o default
  sendo o silêncio; com a ordem de produto, todos os controles nascem com
  tudo ligado (microfone, giroscópio e o resto), e o `false` virou a ÚNICA forma de o usuário dizer
  não, e não gravá-lo é que deixaria o produto decidir por cima do usuário;
* a fonte é **chamável**, nunca uma cópia: o `machine.declare` relê o
  `maquina.json` e REBINDA `daemon._maquina` no "Aplicar" (`ipc_handlers.py`),
  então uma cópia tirada no boot ficaria velha no instante exato em que o usuário
  acabou de escolher. É o mesmo desenho do `DaemonConfig.orcamento_da_mesa`.

QUEM GANHA PONTE, em três caminhos e nesta ordem (03/09/2026)
--------------------------------------------------------------
1. **PROCURA** — `PEDIDOS`, o registro deste módulo. É o caminho automático que
   substituiu a exigência de declarar à mão, e quem escreve nele é a eleição do
   microfone quando o canal daquele controle não está no ar. Um pedido vale
   enquanto o controle estiver na mesa: ao cair do rádio ele é esquecido, e uma
   reconexão não ressuscita microfone nenhum;
2. **declaração** — `DaemonConfig.bt_mic_uniqs` (fiada por `run()` a partir do
   `maquina.json`). Continua valendo inteira: quem já marcou um controle
   continua com a ponte de pé sem precisar tocar em botão nenhum;
3. **a env** `HEFESTO_DUALSENSE4UNIX_BT_MIC=1` — o caminho à mão, que valia para
   TODOS os controles. Saiu em 21/11/2026: desde 18/09 todo DualSense entra por
   padrão, e o único efeito que sobrava da variável era passar por cima do
   microfone desligado na tela de um controle. Hoje são dois caminhos, e a chave
   de cada controle é a única mão.

**E DESLIGAR CONTINUA DESLIGANDO.** Tirar a marca do card no "Aplicar" derruba
a ponte mesmo que houvesse um pedido aberto: o laço vê o `uniq` SAIR da
declaração e solta o pedido junto (`_soltar_os_que_o_usuario_desmarcou`). Sem isso o
gesto mais explícito que o usuário tem — o interruptor — perderia para um toque de
botão feito minutos antes, que é o oposto de quem manda.

O laço de reconciliação vive num `threading.Thread` e DORME num `Event` entre
as varreduras — nunca um laço apertado, nunca um `sleep` de polling de dados.
O áudio em si não passa por aqui: cada ponte tem a própria thread bloqueada no
`read()` do hidraw (o áudio é o relógio).
~~~~

## ControllerOverrides

`src/hefesto_dualsense4unix/profiles/schema.py (classe ControllerOverrides)`. Os overrides por controle dentro do perfil e a fila do que falta.

~~~~text
Overrides POR CONTROLE dentro do perfil (PERFIL-02, 2026-07-16).

Campo ``None`` = sem opinião: o controle herda a seção GLOBAL do perfil
(merge POR CAMPO na aplicação, PERFIL-01 — override parcial nunca apaga a
cor global no replug).

**A EXCEÇÃO É UMA, E É DECISÃO (09/09/2026):** em ``mascara``, ``None``
quer dizer *"volte ao padrão"* — *"Default é Hefesto dualsense padrão"*. O
controle que o perfil não declara **perde** a máscara própria que estivesse
valendo, em vez de mantê-la. A diferença existe porque a máscara é a única
seção cujo estado anterior sobreviveria FORA do perfil: as outras seis são
reaplicadas por inteiro a cada ativação, e a máscara morava num registro
próprio que atravessava a troca. Ver o campo, lá embaixo, e
``manager.apply_controller_mascaras``, que mede o que a devolução custa.

O ALVO É TUDO — DECISÃO, 02/09/2026
-----------------------------------------
*"acelerômetro, giroscópio, e todas as demais features. **é tudo mesmo**"*
— e o usuário marcou junto: teclas e ações de botão, mouse e teclado emulado,
modo (Hefesto/Xbox/Steam) e microfone.

**O QUE ISSO DERRUBA:** esta docstring trazia uma lista de seções *"FORA
porque NÃO TÊM RESPOSTA HONESTA por unidade"*. Essa lista caiu — a resposta
de produto é que tem resposta, e é por controle. As medições que sustentavam a
lista continuam de pé, mas mudaram de papel: não são recusa, são FILA DE
ENGENHARIA, e estão abaixo com o que falta construir em cada uma.

**A ORDEM, e a ORDEM não se inverte:** primeiro o caminho por unidade EXISTIR,
depois o campo entrar aqui. Campo que grava e ninguém lê é pior que campo
nenhum — ele faz a tela prometer: a coluna da aba Perfis acende dizendo
*"este controle tem ajuste próprio"* sobre um valor que nada aplica. Há
régua, e a régua é exaustiva nos dois sentidos:
``tests/unit/test_perfil_por_controle_o_campo_espera_o_caminho.py``
classifica CADA campo desta classe contra o consumidor por-``uniq`` que o
lê, e reprova tanto campo sem consumidor quanto consumidor órfão.

O QUE JÁ CHEGA À PEÇA — e é só o que está declarado abaixo
----------------------------------------------------------
- ``leds`` (lightbar + player_leds + brilho) e ``triggers``, desde
  PERFIL-02: ``manager._controllers_to_specs`` os converte em ``OutputSpec``
  por MAC, e o brilho sozinho vira fator em ``_controllers_to_led_scales``;
- ``rumble``, desde POR-UNIDADE-01 (10/08/2026):
  ``manager._controllers_to_rumble_scales`` devolve ``{uniq: fator}``, que
  o backend aplica na saída de cada handle (``set_rumble_scales``);
- ``speaker``, da mesma sprint: ``manager.apply_controller_speakers`` chama
  ``apply_speaker(uniq=...)`` → ``apply_profile_speaker(uniq=...)`` →
  ``set_speaker_volume(uniq=...)``, com o alvo no parâmetro em toda a
  escada;
- ``mic``, desde MIC-QUINTO-AJUSTE-01 (03/09/2026, decisão de produto):
  ``manager.apply_controller_mics`` chama ``apply_mic(uniq=...)`` →
  ``apply_profile_mic(uniq=...)`` → ``set_microphone_mute(uniq=...)``. É um
  subconjunto — só o ``muted`` —, e ``ControllerMicOverride`` diz por
  medição o que ficou de fora e o que cada um espera;
- ``mascara``, desde MASCARA-NO-PERFIL-01 (08/09/2026, decisão de produto):
  ``manager.apply_controller_mascaras`` escreve a máscara
  daquela peça no registro que ``external_mask.mascara_efetiva`` consulta na
  criação de cada gamepad virtual, e é o perfil que passa a mandar (ver o
  item 3 da fila abaixo, que dizia o contrário até 08/09).
- ``movimento``, desde A-MIRA-POR-MOVIMENTO-NA-TELA-01 (24/09/2026, a
  palavra de produto: o chip «Mira Virtual» no cartão de cada controle):
  ``manager._controllers_to_miras`` monta o arranjo daquela peça por cima
  do do perfil, e o tique o pergunta com o ``uniq`` de cada jogador
  (``roteador_de_movimento.da_peca``).

Fora por decisão, e não por falta de caminho:
- ``label`` — identidade visível é outra frente (4P-03);
- ``mic_led`` — o mic jamais é colateral de troca de perfil
  (AUDIT-FINDING-PROFILE-MIC-LED-RESET-01).

A FILA DO QUE FALTA, ORDENADA POR CUSTO — medida em 02/09/2026
---------------------------------------------------------------
1. O que sobrou do ``mic``, e são os DOIS campos que
   ``ControllerMicOverride`` recusa na borda com a razão escrita. O
   ``muted`` entrou em 03/09/2026 (MIC-QUINTO-AJUSTE-01); faltam:

   - ``volume`` — **A COSTURA DO APPLIER FOI FEITA EM 03/09/2026**, e o que
     falta agora é OUTRA metade. Esta linha dizia que
     ``lifecycle.apply_profile_mic`` "hoje usa a rota GLOBAL
     ``fonte_de_captura_do_controle()``"; **FATO SUBSTITUÍDO**: ele passou
     a chamar ``fonte_de_captura_do_uniq(uniq)`` quando recebe ``uniq``, e
     **não cai** para a rota global quando o ``uniq`` não resolve — cair
     seria escrever no microfone do vizinho, que é o estrago inteiro.
     ``tests/unit/test_o_volume_do_mic_segue_o_controle.py`` morde as duas
     formas.

     O QUE FALTA É ABRIR O CAMPO AQUI, e é decisão à parte: abrir muda o
     que o perfil do usuário aceita no disco. Há teste que reprova no dia em que
     alguém o abrir, para que esse dia seja DELIBERADO;
   - ``button_toggles_system`` — ``hotkey.mic_button_loop`` precisa
     consultar o override daquele ``uniq`` antes de
     ``daemon.config.mic_button_toggles_system``, que é um por máquina.

   **NOTA DATADA — 02/09/2026.** Esta docstring dizia que o ``mic`` não
   cabia aqui porque *"o ``EventTopic.BUTTON_DOWN`` publica ``{"button",
   "pressed"}`` e não carrega uniq, então o laço do mic não tem como saber
   de qual peça veio o toque"*. A frase sobre o ``BUTTON_DOWN`` continua
   verdadeira e o motivo do usuário morreu: o gesto do microfone deixou de passar
   por ali. **O item mais caro da lista virou o mais barato.**

2. ``giroscopio`` e ``acelerometro`` — **SAÍRAM DA FILA EM 04/09/2026**
   (SENSOR-DE-VERDADE-01). O campo é ``sensores``, e ele entrou porque o
   caminho por unidade nasceu primeiro: ``sensor.set`` no IPC, o registro
   por ``uniq`` (``core/virtual_motion.REGISTRO``), a meia-janela zerada no
   que o vpad entrega ao jogo e o ``EVIOCGRAB`` no nó "Motion Sensors"
   pelo ``SensorHub``. Quem o lê por peça é
   ``manager.apply_controller_sensores``.

   **FATO SUBSTITUÍDO:** esta entrada dizia *"não existe no produto nada
   que desligue um sensor"* e que o hub *"só LÊ"*. Passou a existir, e o
   hub ganhou o braço do grab. O que a medição de 04/09 acrescentou, e
   nenhuma versão desta fila previa, é que **o nó evdev não é por onde o
   SDL lê o giro** — ele lê pelo ``hidraw`` — e que em Modo Nativo o
   daemon não está nesse caminho. O limite está escrito em
   ``ControllerSensoresOverride`` e sai na resposta do método.

3. ``mode``, e ele é o único da fila com DOIS eixos. O ``mode`` é da SESSÃO
   (decisão, 10/08/2026): existe um só, e o daemon não pode estar em
   dois ao mesmo tempo. **A MÁSCARA do gamepad NÃO está nessa frase** —
   a frase ficou larga demais e foi reescrita em 15/08/2026
   (MÁSCARA-POR-JOGADOR-01): o co-op cria um gamepad virtual por controle e
   cada um carrega o próprio ``flavor``, então a máscara **é do jogador**,
   com a do jogo como padrão herdado.

   **A MÁSCARA SAIU DESTA FILA EM 08/09/2026 — decisão de produto, MASCARA-NO-
   PERFIL-01.** A pergunta foi *"a máscara por controle deve entrar no
   perfil, junto com luz, gatilho, vibração, som, mic e sensores — ou fica
   da máquina?"*, e a resposta foi *"pode entrar sim"*. **FATO
   SUBSTITUÍDO:** esta entrada dizia *"a máscara não é campo daqui"* e que
   trazê-la *"exige antes uma troca de máscara que NÃO derrube o vpad"*. O
   campo é o ``mascara`` declarado abaixo, e a razão de a porta ter sido
   aberta sem essa troca é a consequência que o usuário sentiu: **trocar de perfil
   trocava o modo e não trocava a máscara de ninguém** — um perfil de jogo
   que precisa do P2 em Xbox não tinha como dizer isso.

   O custo medido continua de pé e não some por decisão: trocar a máscara
   **derruba e recria o gamepad virtual**. O que o desenho garante é que
   isso só aconteça para quem MUDOU — ``apply_controller_mascaras`` escreve
   peça por peça e ``external_mask.vpad_ficou_para_tras`` compara antes de
   recriar, então um perfil que repete a máscara de alguém não o faz sumir
   no meio da partida (é a regra da NUMA-03). Isso vale inclusive para o
   perfil CALADO, que desde 09/09/2026 devolve todo mundo ao padrão
   (decisão de produto): a devolução apaga a entrada, mas só cai o vpad de quem
   estava FORA do padrão — medido, 0 de 4 com a mesa já no padrão.

   ONDE A MÁSCARA É RESOLVIDA, e a resposta continua num arquivo só:
   ``daemon/subsystems/external_mask.py``. O que mudou é o papel dele — de
   DONO da escolha para CACHE do perfil ativo, consultado por
   ``mascara_efetiva`` na criação de todo vpad e no tique do co-op. Ler o
   perfil do disco naquele tique seria a tempestade de syscalls que o mapa
   de motores do ``gamepad.py`` já pagou uma vez.

   O ``mode`` fica na fila; ele é o eixo que continua sendo da sessão.

4. ``mouse``, ``key_bindings``, ``button_actions``, ``teclado_emulado`` e
   ``suppress_desktop_emulation``. Os cinco esbarram na MESMA medição, e
   a medição continua de pé: ``PyDualSenseController.read_state`` diz, em
   comentário de código, que *"INPUT vem SEMPRE do controle PRIMÁRIO"* e
   que a emulação de mouse/teclado/gamepad é **single-controller por
   construção**; o ``Daemon`` tem UM ``_mouse_device`` e UM
   ``_keyboard_device`` (``daemon/lifecycle.py``), alimentados por um
   ``read_state()`` por tique. Guardar por controle é fácil; **fazer valer**
   exige um caminho de ENTRADA por unidade — ler cada peça e despachar para
   o device da peça. É o item mais caro da fila, e é o que destrava os cinco de
   uma vez.

5. ``touchpad``. Continua sem campo em lugar nenhum do perfil e sem tela
   aprovada que ofereça interruptor: na aba Controles ele é leitura viva.
   **É pergunta aberta para quem usa, não dívida com dono** — inventá-lo aqui
   seria feature nova.

A CONTRADIÇÃO ABERTA, E É DO USUÁRIO — não se fecha escrevendo código
-------------------------------------------------------------------
Três frases desta casa não cabem juntas, e a decisão de 02/09 as põe frente
a frente:

- o contrato do topo desta classe: **campo ``None`` = sem opinião**, e
  perfil que não pediu nada não impõe nada;
- o pedido de 18/08/2026, que derrubou o princípio geral: o perfil
  guarda tudo;
- ``D-AUDIO-E-GIRO-NASCEM-LIGADOS`` (25/08): áudio e giroscópio nascem
  **LIGADOS** em todo jogo — que é um default, não uma ausência.

Com "é tudo por controle", os três precisam ser reconciliados POR QUEM USA. Está
registrado, não resolvido.
~~~~

## o boot e o último jogo (`daemon/connection.py`, `utils/session.py`)

`D-1410-O-PERFIL-FICA-NO-ULTIMO-JOGO` (14/10/2026): o perfil do jogo fica depois
que ele fecha, até quem usa mudar ou outro jogo iniciar, e o reinício do serviço não é
nenhum dos dois. Medido no mesmo dia: o daemon reiniciou e subiu na escolha à mão
(o perfil de outro jogo), com o gamepad desligado, por cima do perfil do último jogo,
porque a memória dele era só do processo (`AutoSwitcher._perfil_do_ultimo_jogo`).

A cura: o autoswitch e o lançamento (`origin="launch"`) gravam o perfil em
`ultimo_jogo.json` só na troca; o `_o_nome_que_o_boot_restaura` o põe depois do
Freestyle e do jogo em cena e antes da escolha, e o primeiro pad nasce no modo
dele (`perfil_que_o_boot_restaura`). O gesto do usuário (`gravar_a_escolha`) e o perfil
apagado (`ProfileManager.delete`) tiram a memória. O `resolve_boot_profile`
continua sendo a escolha do usuário: a aba Perfis destaca o que o usuário ativou, não o
do jogo.

**A corrida do boot** (medida às 20h52 de 14/10/2026, com o `dev` `7b5901cca`): o
Ficticio07 fechou, a Steam saiu e o serviço reiniciou com o terminal em foco. O
primeiro tique do autoswitch chegou 1,8 s ANTES do restauro, com a crença `None`,
e a queda do «sem candidato» foi à escolha à mão (o perfil de outro jogo); o restauro
pôs o Ficticio07, e o tique seguinte pôs a escolha à mão de novo. O `_activate` ainda gravou
o perfil da escolha à mão no `ultimo_jogo.json`, porque esse perfil tem regra `steam_app_9938515`
e passava por perfil de jogo: o disco perdeu o jogo de verdade. A cura não depende de ordem
nem de tempo: a queda do «sem candidato» tem um dono, o
`AutoSwitcher._o_ultimo_jogo_que_vale`, que devolve o último jogo antes da escolha
também com a crença vazia. A memória do autoswitch é o espelho do disco, relida no
primeiro tique e sempre que outro troca o perfil (`_perfil_corrente`: o boot, o
lançamento, o gesto do usuário); o disco só vale quando a crença está vazia ou
aponta o próprio jogo, para que o perfil que outro pôs por cima não volte ao jogo.
E o perfil que entra pela escolha nunca grava nem apaga a memória do jogo.

Nota datada de 01/10/2026, que morava na docstring do `_o_nome_que_o_boot_restaura`:
ali morava a RESTORE-ESCOPO-01 (22/07), que pulava todo perfil com regra de janela,
e o Freestyle entrava no lugar (O-MODO-FREESTYLE-03). No disco do usuário isso é
todo perfil que não é o Freestyle: medido no diário de 28 e 29/09, seis boots com a
sessão em Pro Jank Footy, e nenhum abriu no perfil que o usuário tinha ativado. A decisão
de 29/09 revogou a regra para a escolha do usuário.


## o gadget estacionado (`integrations/uhid_gamepad.py`)

O jogo grava o device KS no lançamento com o GUID daquela hora, e o GUID sai do
`usb_device` (`DEVNUM`, `USEC_INITIALIZED`): remontar o gadget muda o GUID, e o
som da partida se perde (a cura 7 do `docs/process/estudos/2026-10-06-o-engasgo-tem-dono/REPASSE.md`).
Por isso, com jogo aberto, o gadget do aparelho que saiu fica de pé, parado no
neutro, e o aparelho que volta o retoma.

**O fantasma se decide pela adoção** (O-P3-VOLTA-INTEIRO, medido às 21h57 de
14/10/2026): o kernel levou 14 s para devolver o `hidraw` do P3, e o prazo de
10 s contado do estacionamento derrubou o gadget um segundo antes de o co-op o
retomar. O dono da decisão é a fábrica do pad (`virtual_pad.make_virtual_pad`,
por onde passa o pad do P1 e o do co-op, no cabo e no rádio): o pad que retomou
o gadget já o tirou da vaga, e o que nasce sem retomá-lo (outra máscara, o
uinput) o derruba na hora. Só o aparelho que está aqui e que nenhuma adoção
decide (a emulação desligada) desce pelo prazo, contado de quando o vigia o viu
de volta. O endpoint de háptica do aparelho segue o gadget: com jogo aberto, ele
fica enquanto a interface em que se ancora ainda é a do gadget dele
(`AltoFalanteSubsystem._aparelhos_de_pe` pergunta `a_porta_e_dele`). Vale para o
estacionado, para o pad do P1 que espera o posto sem descer e para o co-op que
segura o pad na troca de transporte. O jogo ocioso não toca no nó, mas o guardou
pelo contêiner do gadget. Sem jogo, o endpoint desce como antes. Só o laço do cabo
e a ponte do rádio se soltam, porque o aparelho saiu da mesa. O nó de som e o
microfone descem como antes: eles não declaram `sysfs.path`, e o jogo não os
acha pelo contêiner.

## o Aplicar e a trava da mão (`profiles/manager.py`, `ProfileManager.reaplicar`)

O-APLICAR-E-A-ATIVACAO-SAO-UMA-SO-01 (01/10/2026): o «Aplicar» mandava o
`profile.apply_draft`, que levava menos da metade do perfil (ficavam de fora o
volume e o ganho do microfone, os sensores, a máscara, a mira, o modo e a política
de vibração). Desde então ele roda a mesma cadeia da ativação (`_ativar`), e os
appliers recebem a origem `manual` (`D-A-MASCARA-POR-CONTROLE-VALE-NO-APLICAR`).

`D-1410-O-APLICAR-SEGURA` (14/10/2026): a D-0110 deixava o «Aplicar» sem a trava
da troca à mão, e com o terminal em foco o autoswitch caía no «sem candidato» e
devolvia a escolha aos 12 s (`DEFAULT_DEBOUNCE_SAIDA_SEC`), por cima do perfil que
o usuário tinha aplicado. Agora o `reaplicar` arma a trava com o mesmo dono do «Ativar»
(`armar_a_trava_da_mao`), e quem a solta é o mesmo de sempre: o próximo gesto
do usuário, outro jogo com perfil em foco, o lançamento de um jogo com perfil
(`_a_trava_da_mao_segura`, `origin="launch"`). Ele continua sem gravar a escolha
nem o último jogo, que é a parte da D-0110 que fica: o boot não aprende um perfil
que o usuário não escolheu. **Só o gesto prende** (parte 3, as respostas de produto, 14/10/2026: só o Aplicar prende). O funil dos
ajustes das abas (`interface/pacotes/perfil.gravar_e_reaplicar`) também passa pelo
`profile.reaplicar`, mas sem o parâmetro `prender`: o ajuste numa aba não arma a trava, e o
autoswitch segue trocando de perfil por janela depois dele (Kodi, Navegação). Quem pede `prender`
é só o «Aplicar» do rodapé e o «Voltar à de ontem» (`ponte.profile_reaplicar(nome, prender=True)`);
o padrão do IPC é sem trava, e `tests/unit/test_o_aplicar_segura.py` nomeia os chamadores.

## O sensor.set (`daemon/ipc_handlers.py`, `_handle_sensor_set`)

Decisão de 04/09/2026: o sensor.set funciona de verdade, para os dois sensores, independente do modo e da máscara.

TRÊS ESCRITAS, a ordem é o contrato:

1. o registro vivo (`core/virtual_motion.REGISTRO`), que o report consulta a ~250 Hz e o jogo sente;
2. o perfil (`ControllerOverrides.sensores`), para sobreviver ao replug e à troca de perfil;
3. o `EVIOCGRAB` no nó «Motion Sensors» (e, desde 15/10/2026, no «Touchpad»), pelo `SensorHub`, que alcança
   quem lê evdev direto.

A resposta diz qual metade pegou (SENSORES-NO-JOGO-02, 13/09/2026, §1): o zero em Modo Virtual era da libSDL2
2.30.0 do sistema (nos runtimes da Steam o vpad expõe os dois sensores, pareados pelo `uniq`); em Nativo o giro
chega ao SDL pelo `hidraw` do físico, onde o daemon não está no caminho. Logo o alcance é parcial e a resposta o
diz, em vez de um «aplicado» falso.

O `touchpad` (O-TOQUE-LIGADO-OU-DESLIGADO-POR-CONTROLE-01) faz as mesmas três escritas. Desligado com jogo aberto
zera os contatos no `REGISTRO.filtrar` e o hub agarra o nó; Ligado só agarra quando o jogo recebe o toque pelo
vpad (hoje: a máscara efetiva da peça é DualSense). `touchpad_alcance` é `hidraw` no Nativo e com o Steam Input
do jogo ligado, onde só o nó do sistema (o cursor) é alcançado.

## o Testar da aba Vibração (`interface/pacotes/a05_vibracao.py`, `testar`)

Pedido de 07/09/2026: o botão Testar fica ligado e reflete as barras ao vivo, junto
com quem mexe, e o Parar encerra o teste. Era um pulso de meio segundo, e o pulso não responde
*«quanto é 40%?»*: a mão precisa estar no controle enquanto a outra arrasta a barra. O `_refrescar_o_teste`
reenvia o par a cada mudança de barra, e a mão só volta ao jogo quando o usuário clica em Parar.

Um teste por controle (03/10/2026, quem usa: *«vibração e háptico é por cada controle e precisam funcionar em
independente. hoje se eu clico em um o outro controle para de ter o efeito»*): o pedido leva o `uniq`
(`rumble_set_checked(..., uniq=...)`), o serviço guarda um par por controle e a aba não mira mais o seletor
global (`controller.target.set`), que fazia o serviço inteiro seguir o último clique. O Testar de um controle só
cala o teste da háptica DELE (os dois se excluem no mesmo controle, D-0210).

A checada, e não a crua: a recusa do modo nativo vem no corpo da resposta, e foi por não a ler que a aba
anunciou «vibração travada» com o motor parado (NATIVO-RUMBLE-01). O par sai reduzido pela barra de cada motor
(`_par_das_barras`, para a inversão `weak`/`strong`).

Com `padrao` (15/10/2026, A-ABA-VIBRACAO-DO-TODO-01): Batida, Onda e Tranco tocam uma vez pela fila do controle
(`padroes_de_vibracao.tocar`), e a mão volta ao jogo sozinha no fim.

## o pacote da aba Vibração (`interface/pacotes/a05_vibracao.py`, `pacote`)

O pacote delega a `app/telas/vibracao.pacote_da_mesa`. Essa função já existia e nunca tinha sido ligada: o
`casa-sabe` denunciou que `app/telas/vibracao.py` tinha funções públicas (`pacote_da_mesa`, `pacote_da_coluna`,
`degraus_da_forca`, `motores_do_controle`, `teto_da_barra`) sem chamador em produção, listadas como promessa sem
caminho desde 31/08/2026; as duas que só serviam à remontagem e ao eco do clique (`estado_da_coluna`,
`gesto_do_clique`) saíram em 28/09/2026 (A-TELA-PERGUNTA-AO-DONO-01). A função é mais completa que o pacote de antes
(a largura da barra já em `%`, o número formatado, o `sabe` que distingue zero de não sei, a cor do plástico e o
`treme` por motor), e reescrevê-la seria duplicação.

O nome `forca` não sai do pacote desde 02/09/2026. O pintor procura um valor por
`[data-campo=X],[data-papel=X],[data-hef=X]` (`interface/hefesto_vivo.py`), e nesta página `forca` é as duas
coisas: o `data-campo` do número do multiplicador e o `data-papel` dos quatro degraus mais o da linha inteira do
«Personalizado». Emitir a chave `forca` escrevia `"balanceado"` em dez elementos por tique: os quatro botões
perdiam o rótulo (os quatro viravam a mesma palavra) e a linha do «Personalizado», um `<div>` com filhos, perdia
os filhos pelo `textContent` (o trilho, o número e o «Máx», com os endereços `forca-pct` e `mult`). Medido em
02/09/2026 numa foto da aba com o daemon vivo. O número passou a se endereçar por `mult` (`aba05._barra`,
`campo_num`); o trilho segue `forca-pct`. A régua `test_a_vibracao_nao_escreve_no_botao.py` reprova o nome que
volte a ser valor e clique ao mesmo tempo.

## luz_animada (`daemon/subsystems/luz_animada.py`)

O efeito vive no perfil como texto (`base;cores;ritmo`), e não como nome da biblioteca da interface: o perfil
exportado anima igual em outro computador, e o daemon não lê a `luz_meus_efeitos` da interface. Texto ilegível
volta `None` (luz fixa), porque um enfeite não derruba o perfil.

O quadro pinta a barra sem entrar em camada nenhuma (`pintar_a_barra_sem_lembrar`), e ao sair do efeito o laço
devolve a barra ao desejado (`reassert_resolved_outputs`). A camada do jogo só escreve com o jogo em foco
(`set_game_output_for` retém a luz enquanto a autoridade é `daemon`). A da usuária foi a primeira escolha e caiu
na conferência de 15/10/2026, com o backend real: o quadro tomava o lugar da cor do perfil daquele controle (o
controle voltava na cor global do perfil depois da «Luz fixa»), soltava a cor que o jogo pintou, e o soltar
apagava o preto do «Sem efeito» meio segundo depois do clique, reacendendo a barra.

O pulso do tiro (`AtuadorDaLuz`) pinta pela camada do jogo e segura a barra até a volta; enquanto
`TatoVivo.segurando(CANAL_LUZ)` tem o controle, o efeito espera sem escrever, e o primeiro quadro da volta sai
mesmo igual ao último. Sem isso o quadro seguinte, 33 ms depois, apagava o pulso.

A política de «quem manda» é a `tato_vivo.decidir`, perguntada como se houvesse jogo: no Modo Nativo e com o jogo
pintando a barra o laço cala. Sem pad virtual não há efeito. O piscar tem o teto de 3 Hz da WCAG 2.3.1, o mesmo do
pulso por tiro; o respirar e o arco-íris saem a 30 quadros por segundo no máximo, e quadro igual não sai.

## o `resolver` das ações de botão (`core/acoes_de_botao.py`)

A docstring antiga, movida para cá em 15/10/2026 (a do código ficou com o contrato):

    As escolhas do perfil, separadas por QUEM as atende.

        Devolve três sacolas, e a terceira é a que impede o silêncio:

            do_mouse    botão -> `BTN_*`, para o `UinputMouseDevice`
            do_teclado  botão -> tupla de `KEY_*`/`__OSK__`, para o teclado virtual
            sem_dono    os botões cuja escolha ninguém atende HOJE

        O PS NÃO ESTÁ EM NENHUMA DAS TRÊS, e tem porta própria: :func:`acao_do_ps`.
        O atendente dele não é device — é o callback do `ps_solo`. E os botões
        CALADOS também não estão em nenhuma: quem os nomeia é :func:`botoes_calados`,
        porque o device de mouse precisa saber quais foram calados de propósito para
        tirá-los dos mapas do d-pad e do tap.

        `escolhas=None` devolve o de fábrica — é o mesmo contrato de
        `Profile.key_bindings`, e vale a mesma frase do esquema: `None` HERDA, `{}`
        seria "nada em botão nenhum", que é outra coisa.

        `key_bindings` É A CAMADA DO MEIO — 06/09/2026, ONDA3-MOTOR-01. A CAMADA existe
        porque o `apply_button_actions` reescreve o conjunto INTEIRO do teclado
        virtual com o que sai daqui, DEPOIS de o `apply_keyboard` ter escrito o que
        o usuário digitou na janela antiga: sem herdar, todo atalho da janela morria na
        ativação seguinte de qualquer perfil que tivesse `button_actions`. As regras
        e a razão de o `r3` ficar fora estão em :func:`tabela_efetiva` e em
        :data:`DOMINIO_DO_TECLADO`. Omitir o parâmetro é o contrato de antes, byte
        a byte — os três chamadores que não o passam não mudam de resposta.

        AS DUAS LINHAS DOS ANALÓGICOS são lidas pelo device: o token PRÓPRIO
        (`__CURSOR__` na esquerda, `__ROLAGEM__` na direita) é o de fábrica e não
        viaja; `— Nada —` desliga o eixo e chega por :func:`botoes_calados`; qualquer
        outro token desliga e viaja em `do_mouse`, e a linha cai em `sem_dono`, porque
        ninguém atende aquela escolha. A exceção são as teclas do analógico
        (:data:`TECLAS_DO_ANALOGICO`): o `TabelaNoJogo` as emite, e a linha tem dono; em
        botão que não é analógico as teclas não têm dono. Antes disto o cursor andava qualquer que fosse
        a escolha, e a tela oferecia a linha sem dono.

        OS DOIS GATILHOS SÃO LINHA PRÓPRIA, sem espelho no `cross` e no `triangle`:
        `l2` e `r2` entram em `do_mouse` ou em `do_teclado` como qualquer botão.

## As barras e as listas por peça (`app/ipc_bridge.py`, `rumble_motores_set`)

Decisão, 04/09/2026: a barra não manda o par `rumble.set` agora, a barra é POLÍTICA e MULTIPLICA o
degrau da coluna (`efetivo(motor) = degrau x barra(motor)`). O corpo traz `status` (`ok`,
`sem_controle`, `sem_endereco`, `sem_perfil`), o `motivo` quando recusa, o `perfil` em que gravou, se
`gravado` de fato (regravar perfil idêntico troca a data do arquivo e faz o daemon reaplicá-lo) e os
`forte_pct`/`fraco_pct` que passaram a valer, que é o que a tela pinta de volta. A tela NÃO digita a
faixa nem o padrão: quem recusa fora de 0-100 é a borda do esquema, e o 100 do «sem opinião» chega no
estado completo do daemon como `rumble_motor_pct_padrao`. O ganho da háptica (`haptica_pct`, 0-200,
O-GANHO-DA-HAPTICA-TEM-DONO-01) vai no mesmo pedido, e o padrão chega como `haptica_pct_padrao`.
`efeito_haptico` e `efeito_imersao` (15/10/2026) são as duas listas da aba Vibração: `do_estilo` apaga
a chave, e a resposta devolve cada uma (o valor ou `do_estilo`).

## Os tópicos do barramento (`core/events.py`)

Saíram da docstring do módulo em 16/10/2026 (a régua do texto enxuto), com os dois dos acessórios:

- `state.update` o `ControllerState` completo; `button.down` / `button.up` a mudança de botão;
  `battery.change` a bateria depois do debounce (ADR-008); `controller.connected` / `controller.disconnected`;
  `trigger.set` e `led.set` o que foi aplicado de fato;
- `jogo.vibracao` o par que o jogo pediu a UM controle e o que chegou aos motores; `jogo.fechou` o jogo em
  cena saiu; `perfil.trocou` o perfil efetivo mudou (estado guardado: quem assina depois recebe o de agora);
- `acessorios.gesto` o gesto do PS que a modificação de acessórios executa (`sobe`, `desce`, `para`…);
  `acessorios.estado` o que a modificação devolve (ligada, nível, perfil, aparelhos), também estado guardado.

## A carta de quem não tem lâmpada (`core/backend_pydualsense.py`, `_cartas_locked`; `identity.py`, `numeros_ao_sentar`)

OS-QUATRO-EM-HARMONIA-01, item 2 (medido 14/10/2026, 10h42m09): com um recém-chegado ainda sem
lâmpada, a carta de TODOS caía para a fila gravada, a escala de outra sessão, e o P1 sentado na
lâmpada 1 passava a ser o 3º da fila. O posto pulou três vezes em 3 s, e o co-op recriou os pads com
o jogo aberto. A cura (`b9dbede00`) pôs quem não tem lâmpada DEPOIS de quem tem.

A MAC-DA-VOLTA (17/10/2026): o backend escolhe o primário no hotplug, ANTES de o `sync_connected` pôr
na mesa quem chegou. Quem volta depois do prazo do lugar guardado não tem lâmpada ainda, e o «depois
das acesas» dava a ele uma carta provisória que virava no tique seguinte, quando a lâmpada dele
acendia com o número de antes. Nesse meio tique o co-op recriava os pads para a carta provisória, o
pad do P1 seguia vestindo quem passou a secundário, e esse controle ganhava também um secundário: dois
pads vivos para um aparelho (101 casos em `test_a_entrada_de_cada_jogador_chega_inteira.py`). Antes de
`b9dbede00` funcionava porque a fila gravada, valendo para todos, coincidia com a ordem da volta.

A cura pergunta ao registro a mesa que vai sentar (`numeros_ao_sentar`), com a mesma conta do
`sync_connected`: a onda de chegada que quem volta conserva (D-30), a onda nova para quem estreia na
sessão, e os lugares guardados soltos por gente nova salvo com o jogo segurando os prazos (D-3009).
Quem volta é o 1 já no hotplug, e a carta não troca quando a lâmpada acende; quem estreia continua
depois de quem está, que é o caso de 14/10. A régua do ensaio (`MesaDoJogo.conferir_invariantes`)
reprova um aparelho com dois pads vivos fora da autoridade do jogo.

## O AnunciadorDoJogo (autoswitch.py), 18/10/2026

Nasceu em A-VIBRACAO-DO-CONTROLE-CHEGA-AOS-ACESSORIOS-PELO-PROTOCOLO-DE-APARELHOS-01 e olha o que o serviço já sabe a cada
tique do autoswitch: o perfil ativo do store (que toda ativação publica, de qualquer origem) e o `appid_em_cena`.
Em OS-ACESSORIOS-SEGUEM-OS-JOGOS-ESCOLHIDOS-COM-A-FORCA-NO-DESLIZANTE-01 o evento deixou de levar a categoria do
jogo (`marcas`) e passou a dizer QUAL jogo é, porque a extensão segue uma lista de jogos escolhidos. O estilo é
recalculado só quando o arquivo do perfil muda. O jogo por controle ainda não existe (perfil e `appid_em_cena`
são um por sessão), por isso o resolvedor padrão devolve o jogo da sessão e o `jogo_de` espera quem o souber.

## O tema de cores (`mods/tema.py`), 20/10/2026

`src/hefesto_dualsense4unix/mods/tema.py (docstring do módulo)`. A docstring de antes, com o rótulo e os acentos que entraram na régua (O-ROTULO-E-OS-ACENTOS-ENTRAM-NA-REGUA-DO-TEMA-01).

~~~~text
O tema de cores de uma modificação: troca tokens do ``:root``, e só se o texto continua legível.

O produto põe por cima das páginas publicadas uma folha de usuário (``interface/janela.py``); o
tema é uma segunda folha, depois da folha, que só redefine cores. Nada além disso passa:

* a folha é UM bloco ``:root{…}``, sem seletor, sem ``url()``, sem ``@import``: o tema não
  esconde botão nem busca nada fora;
* só os tokens de :data:`TOKENS_DA_CASA` e os das categorias da aba Conexões (``--c-<tipo>`` na
  régua, ``--sala-<tipo>`` na sala); os plásticos (``--cosmic-red``…) ficam fora, porque a
  identidade de cada controle vem do aparelho;
* o valor é uma cor escrita por extenso (``#rrggbb``, ``rgb()``, ``rgba()``), nunca ``var()``;
* cada texto de :data:`TEXTOS` (o rótulo de campo entre eles) contra cada fundo de :data:`FUNDOS`
  passa de 4,5:1, o limiar medido em 30/08/2026 para texto pequeno; cada acento de
  :data:`ACENTOS` passa de 3:1 (:data:`LIMIAR_DO_ACENTO`). O reprovado não liga, e a frase diz o
  par e o número.

Os valores da casa são lidos do ``:root`` da página publicada (:data:`PAGINA_DOS_TOKENS`): o tema
que troca só o fundo é medido contra os textos de verdade. O apelido da casa (``--rot-campo``
é ``var(--green)``) segue o token que ele nomeia, como o navegador pinta.
~~~~

## Os externos na mesa (`app/actions/home_actions.py`, `externos_na_mesa`), 21/10/2026

`src/hefesto_dualsense4unix/app/actions/home_actions.py (docstring de externos_na_mesa)`. A docstring de antes, com o teto de quatro que entrou em A-TELA-MOSTRA-NO-MAXIMO-QUATRO-CONTROLES-01.

~~~~text
Os controles que o Hefesto VÊ e não adota — I5 (25/08/2026).

Duas fontes, nesta ordem, e a primeira é a que a foto usa:

1. ``state_full["external"]``, quando o payload o trouxer. **Medido por
   leitura de código em 25/08/2026: o `daemon.state_full` de HOJE não
   publica essa chave** — a chave existe só na resposta de ``controller.list
   {"external": true}``. Isto resolve a hipótese 3 do §2.5 da sprint ("o
   daemon publica `external` quando há um externo na mesa?"): **não
   publica**, e o `external=null` medido no ensaio não distinguia as duas
   coisas porque a chave nunca existiu ali. O ramo fica porque é por ele
   que o dublê da foto alimenta a aba, e porque um daemon mais novo que
   passe a publicá-la é atendido sem uma linha a mais;
2. o inventário que a própria aba pediu ao daemon no tique lento
   (``_maybe_fetch_externos``), que é como a aba Configurações e a aba
   Status já fazem — a enumeração de evdev mais a sonda de holders custa
   10-40 ms e um subprocess, e não pode entrar no caminho quente.

Lista vazia é "não há" **ou** "ainda não perguntei", e quem chama trata as
duas do mesmo jeito: não desenha card nenhum. A diferença só importaria
para acusar ausência, e esta aba não acusa.

**SÓ QUEM TEM NÚMERO DE JOGADOR** (A-TELA-MOSTRA-NO-MAXIMO-QUATRO-CONTROLES-01, 20/10/2026,
*«4 controles no Max.»*): com os quatro DualSense ligados o externo fica sem lugar de co-op
(`player_slot: null`) e não ganha cartão; a tela mostra no máximo quatro, os DualSense
primeiro. O número é o de :func:`external_controllers.slot_of`, o mesmo do LED.
~~~~

## A variante escura do tema (`interface/tema_da_sessao.py`, `pedir_a_variante_escura`), 21/10/2026

BUG-GUI-COSMIC-WIDGET-CONTRAST-01: em COSMIC a sessão **não** aplica a variante escura do tema
GTK por padrão — medido no ensaio em 04/09/2026, com a sessão inteira em escuro:
`gsettings org.gnome.desktop.interface color-scheme` = `'prefer-dark'` e, ao mesmo tempo,
`Gtk.Settings gtk-application-prefer-dark-theme` = `False`.

Sem o pedido, todo widget que o CSS do aplicativo não alcança herda o claro do sistema. Na janela
do WebKit isso é o defeito que o usuário fotografou em 04/09: o popup de um `<select>` aberto nasce
branco, com a linha azul do sistema, no meio de uma interface escura. O popup é desenhado pelo
WebKit fora da página — CSS de autor não o alcança, e `color-scheme: dark` também não (medido nos
dois, no WebKitGTK 2.52.6: as duas fotos saíram idênticas, brancas).

**Nota de 01/12/2026 (a lista aberta branca com o tema ausente):** o nome do tema GTK da sessão, ou o
padrão do sistema, que o disco não tem faz o GTK cair no Adwaita claro e ignorar
`gtk-application-prefer-dark-theme`; medido num lar sem o `Pop-dark` e com o padrão `Yaru` ausente, o
popup do `<select>` saía branco, e com o `Adwaita` nomeado saía escuro. Um tema instalado só claro (sem
`gtk-dark.css` e sem `-dark` no nome) também o pinta branco, e o GTK acha o tema também em pastas
`gtk-3.N` (a `gtk-3.20`, por exemplo). `pedir_a_variante_escura` põe o `Adwaita` quando o tema atual não
pinta escuro (`tema_que_pinta_escuro`), e o tema claro devolve o da sessão. Os de dentro do GTK ficam
como estão: o `HighContrast` escolhido segue claro. A caixa fechada nunca foi o defeito do produto:
a folha da casa tira o `appearance` da caixa em toda página, e o branco das fotos do desenho vinha do
WebKit sem a folha.

A função existe separada porque a regra morava dentro do `apply_theme`, que também carregava o CSS
Drácula da janela antiga: a janela do WebKit não quer esse CSS, mas quer exatamente esta linha, e
nasceu sem a linha. É o padrão que a casa persegue: a casa sabe e o produto não faz.

## abrir (`interface/abrir.py`), a entrada que abre a janela

Pedido de 29/08/2026: o lançador.sh mostra a logo do app na dock. Em 07/10/2026 o
ensaio achou a segunda porta: o console script `hefesto-dualsense4unix-gui` ia direto ao piloto, e
a janela da bandeja se anunciava `hefesto-dualsense4unix-gui`, nome que nenhum `.desktop` casa (dock
com a engrenagem). O corpo do antigo envoltório mora aqui, no pacote, porque o wheel não leva
`scripts/`; dele saem dois chamadores e nenhum terceiro: o console script (`entrada`) e o calço
`scripts/abrir_interface.py` (`abrir`), que o `run.sh --gui` continua chamando.

### O QUE FALTAVA, MEDIDO

O piloto cria a janela sem `prgname`, sem `program_class` e sem ícone. Medido em Xvfb lendo do
servidor X com `xprop`, a janela publicava `WM_CLASS = ("controles_vivos.py",
"Controles_vivos.py")`; o cosmic-comp publica o SEGUNDO campo como `app_id`. Nome de script, dock
com ícone genérico.

### AS TRÊS LINHAS QUE CURAM, e por que são de PROCESSO e não de janela

`Gdk.set_program_class` conserta TODA janela do processo, inclusive as que o piloto ainda não abriu
(`Gtk.Window.set_wmclass` é por janela e depreciado). O `GLib.set_prgname` dá o `app_id` do Wayland.

### O ÍCONE TEM DOIS CAMINHOS, e o segundo é o que funciona SEM INSTALAR

`set_default_icon_name` só resolve se o ícone estiver no tema `hicolor`, isto é, depois do
`install.sh`. Antes disso se carrega o PNG do disco, que vira `_NET_WM_ICON` na janela. Num pacote
sem a árvore o PNG não existe, e o ícone vem do tema que o pacote instala.

### OS BOTÕES DA JANELA SAEM À ESQUERDA, E A CULPA NÃO É DO CÓDIGO (02/09/2026)

O `gtk-decoration-layout` da sessão do usuário é `close,maximize,minimize:` (em
`~/.config/gtk-3.0/settings.ini` e no gsettings), e vale para todo aplicativo GTK. **NÃO SE CONSERTA
AQUI**: um aplicativo que chamasse `set_decoration_layout` ignoraria a escolha global do usuário. O
conserto é de UMA LINHA na máquina do usuário.

### UMA JANELA POR TELA, E O SEGUNDO CLIQUE A TRAZ PARA A FRENTE (28/09/2026)

Clicar duas vezes no ícone abria duas janelas. O modelo *primeira vence* volta aqui (`tomar_a_vez`):
a janela aberta recebe o pedido pela porta da janela (um socket no runtime, NUNCA um sinal: o WebKit toma
o `SIGUSR1`), vem para a frente e responde; o segundo processo sai com `rc=0` antes de importar o
GTK. A janela que não responde não segura o clique. O lock é POR TELA (`nome_da_vez`) e só vale
quando a janela vai para uma tela de verdade (`HEFESTO_NA_TELA=1`, sem `--oculta`).

### A GUARDA DA TELA RODA DENTRO DA ENTRADA, NUNCA NO IMPORT

`garantir_tela_de_mentira` desvia o GTK para um Xvfb próprio quando `HEFESTO_NA_TELA` não vale `1`.
A entrada do produto (console script) põe o padrão `1` ANTES da entrada, porque a bandeja que abre o
painel não declara a variável; o calço da árvore (`run.sh`) não põe, e os instrumentos que o chamam
seguem na tela de mentira. Em `abrir.py` nada roda no import.

### O CACHE DE LOADERS DO GDKPIXBUF SE CONFERE AQUI, ANTES DO GTK

`app/arranque.sanear_loaders_do_gdk_pixbuf` descarta o `GDK_PIXBUF_MODULE_FILE` herdado de um
terminal empacotado quando os módulos dele são de outro confinamento. Só serve antes de qualquer
`gi.repository`; por isso o piloto, que importa o Gtk no topo, NUNCA é importado aqui no topo: ele
roda por `runpy.run_module`, depois da identidade.

### A INTERFACE LÊ O SERVIÇO, E O TRAZ DE VOLTA SE ELE ESTÁ PARADO (22/10/2026)

A interface lê `daemon.state_full` do daemon que estiver no ar. Esta entrada não mexe em socket nem em
config; o que o usuário faz pelo serviço é `trazer_o_servico`: o «Sair» da bandeja para o serviço, e a
janela reaberta pelo dock era um visor de nada, com o Ativar da aba Perfis recusando
(O-ATIVAR-DO-PERFIL-VALE-OU-A-TELA-DIZ-POR-QUE-01, o `stop` das 20:17 medido no diário). O Parar
da aba Sistema é escolha e fica: ele deixa a marca `MARCA_DO_PARAR` no runtime da sessão.

## A escolha de máscara (`daemon/subsystems/external_mask.py`, `escolher_a_mascara`), 25/10/2026

**Uma porta só desde 14/09/2026** (TROCA-DENTRO-DO-JOGO-01). O chip do cartão da aba Jogar entrava pelo handler
do socket (`gamepad.mask.set`), e o gesto PS + L3 alcançava esse handler privado por
`daemon._ipc_server._handle_gamepad_mask_set`, um método achado por string num atributo sem tipo. A casa já tinha
recusado isso em 13/09, quando a regra de em que perfil gravar saiu do handler porque *"o gesto não passa pelo
handler"* (`profiles/manager.py`).

**O perfil grava depois de o aparelho trocar**, como o modo (`Daemon.gravar_o_modo_escolhido`). Antes, o perfil já
tinha a máscara nova quando a barra de luz ainda dizia falha, e a aba Jogar acendia um chip que o jogo não via. Sem
vpad de pé (a Navegação), a escolha vale para o próximo: é o pedido de 13/09, de escolher máscara com o Hefesto
desligado.

**O P1 que nasce pelo fio** (O-GESTO-QUE-PEDE-O-P1-RESPONDE-QUANDO-ELE-EXISTE-01, 25/10/2026). Desde que o pad do P1
nasce fora do tique, o aparelho que «vestiu» na hora da escolha ainda não existia: a rota respondia em ~1 ms e o
perfil já guardava a máscara com o pad por nascer, sem saber se ele nasceria. Agora a conferência, a volta do
registro e o perfil correm no tique em que o pad se instala, com o desfecho dele (`gamepad.seguir_o_p1_uma_vez`); a
rota `gamepad.mask.set` espera esse desfecho pelo mesmo dono da `gamepad.emulation.set`
(`gamepad.esperar_o_p1_que_nasce`, prazo `PRAZO_DO_P1_QUE_NASCE_S`), e a interface lhe dá esse prazo com folga
(`TETO_DO_GESTO_QUE_PEDE_O_P1_S`). O PS + L3 roda no tique e não pode esperar: ele deixa o passo para o desfecho.

## A Navegação Interna tem um dono por vez (`interface/navegacao_interna.py`), 26/10/2026

**Um controle navega por vez** (O-BOTAO-QUE-TRAVA-A-NAVEGACAO-DOS-CONTROLES-01). Com dois a quatro controles na mão e
a Interna destravada, cada um movia a seleção ao mesmo tempo, e a tela virava um caos. A regra mora no `Navegador` da
janela, e não no daemon, porque só ele vê as três fontes da navegação: os toques que o daemon conta (o direcional, o
X, o O, o R1 e o L1) e o analógico esquerdo e o touchpad, que ele lê do `inputs` de cada controle. Uma regra só nos
toques do daemon deixava o analógico e o dedo de todos andarem juntos, e uma segunda regra na janela brigaria com a primeira.
Quem mexe primeiro fica com a navegação até ficar parado por `PRAZO_DO_DONO_S` (3 s), ou até sair; o que os outros
fazem nesse tempo se perde (não volta depois). O Start fica de fora: ele guarda o perfil de todos, de qualquer
controle (a escolha de 22/10). A trava (`ligada` falsa, escrita pelo botão da moldura de toda aba pelo
`navegacao.interna.set`) cala todos no daemon: nenhum toque se conta, nenhum botão sai do jogo e a janela não navega.

## haptica_do_cabo

`src/hefesto_dualsense4unix/integrations/haptica_do_cabo.py (docstring do módulo)`. O laço do cabo, do endpoint do aparelho à placa, sem portão de quem mexe (26/10/2026).

~~~~text
A háptica do cabo passa pelo endpoint do aparelho — A-HAPTICA-E-POR-APARELHO-01.

**O QUE MUDOU, 28/09/2026.** Pelo cabo o jogo tocava direto na placa de som do
controle, e o registro que o jogo lê (o device KS do prefixo) levava o
``BUSNUM-DEVNUM`` DAQUELE aparelho naquele instante: o cabo que chegava com o
jogo aberto não tinha bloco, e o que caía por ``-71`` e voltava com outro
``DEVNUM`` ficava com um bloco que não casava mais. E a escolha (b) do usuário
(``D-2709-A-VIBRACAO-VAI-A-QUEM-TEM-O-CONTROLE``: vibra quem está com o
controle na mão, no cabo e no rádio) não tinha onde se aplicar no cabo.
**Caducou em 26/10/2026**: o jogo manda e o controle obedece.

O jogo casa o endpoint do APARELHO (``endpoint_de_haptica``, um por DualSense
desde 02/10/2026; de 28/09 a 02/10 era um por lugar), e este módulo o leva à
placa do controle: UM laço por controle no cabo, do monitor do endpoint à
placa, nos quatro canais, pelo dono dos laços
(``integrations/laco_de_audio.Lacos``, ``LATENCIA_MS``). A chave do laço é a
marca do aparelho: renumerar a mesa não troca laço nenhum, e quando o cabo
volta com outro ``DEVNUM`` o laço aponta para a placa nova e o bloco do
aparelho não muda.

O QUE O JOGO TOCA NO ENDPOINT DE UM CONTROLE CHEGA A ELE (A-HAPTICA-E-DO-JOGO-
SEM-PORTAO-DE-QUEM-MEXE-01, 26/10/2026): os quatro canais passam, os traseiros
(os motores) pelo ganho do controle. Não há portão de quem mexeu: o jogo
individualizado toca em cada endpoint o que é de cada um, e o jogo de um
jogador que toca em todos chega a todos. O ganho é o volume do fluxo do laço
na placa (``1.0000 1.0000 G G``), e não dois laços: um laço de dois canais
``[ FL FR ]`` lendo um monitor de quatro faria o PipeWire misturar os
traseiros na frente, e o motor tocaria no alto-falante.

O ALVO É O ``object.serial``, E NÃO O NOME (:func:`alvo_do_no`): pedido pelo
nome do monitor, o PipeWire liga o fluxo de captura à FONTE PADRÃO sem erro
nenhum — a fonte padrão desta máquina é o microfone do controle, e foi assim
que a ponte do rádio mandou a voz do usuário ao alto-falante (SOM-ECO-02, medido em
16/09/2026, ``alto_falante_bt.argv_do_gravador``). Pela mesma razão, quem
derruba o endpoint de um aparelho solta o laço dele ANTES (:meth:`soltar`): um
laço cujo alvo some pode ser religado à fonte padrão.

E PEDIR SEM CONFERIR É A FORMA DO DEFEITO (a outra metade da SOM-ECO-02): na
volta seguinte à que ligou o laço, o lado de captura dele é conferido no grafo
(``alto_falante_bt.conferir_o_alvo_do_gravador``). Ligado a outro nó que não o
endpoint do aparelho, o laço cai e aquela rota não se religa — a voz do usuário nunca
vai à placa do controle. Sem conseguir olhar, o laço fica e a volta seguinte
olha de novo: derrubar por não ter olhado trocaria um defeito raro por um mudo
garantido.

**O que não se mediu aqui:** o atraso do laço no controle na mão (o critério
de pronto pede dentro dos 50 ms do dono dos laços) e a vibração com o jogo
aberto. As duas são a prova no aparelho, e são do usuário.
~~~~

## quem_o_jogo_le

`src/hefesto_dualsense4unix/integrations/quem_o_jogo_le.py (docstring do módulo)`. O sinal do evdev que votava no portão de quem joga; aposentado em 26/10/2026 junto com o portão.

~~~~text
Quais controles o evdev diz que o JOGO lê — uma PISTA, que não vota.

**DESDE 26/10/2026 NÃO HÁ PORTÃO DE QUEM JOGA** (A-HAPTICA-E-DO-JOGO-SEM-
PORTAO-DE-QUEM-MEXE-01): o que o jogo toca no endpoint de um controle chega a
esse controle, sem depender de quem mexeu (``D-2609-QUEM-JOGA-E-QUEM-MEXE``
caducou). Este módulo ficou com a pergunta dos pids do jogo
(:func:`pids_de_jogo`) e o retrato do que o jogo segura; o conjunto de
:func:`quem_o_jogo_le` não alimenta mais decisão nem diário. O texto abaixo é o
registro de 20 e 25/09, quando o evdev votava.

**A CORREÇÃO É DO USUÁRIO, 20/09/2026, e derrubou a premissa de uma sprint inteira:**

    "na real o certo não era somente o controle do player 1 receber a vibração?
     pq é um jogo de um player e o erro era que o player 3 tava recebendo a
     vibração de forma espelhada"

A `O-ROTULO-QUE-COLIDE-01` leu a queixa como *"dois controles não vibram"* e
curou a colisão de nomes dos gravadores. A colisão era real e a cura fica — mas
a cura não era a causa. A causa é que **o modo háptica entrava em todo controle
cujo endpoint tivesse stream**, e num jogo de um jogador isso não é ninguém
além de quem segura o controle.

E a colisão era, por acidente, o que segurava os outros dois: medido no journal
do ensaio, 1 controle entrou em háptica e 270 tentativas de cada um dos outros dois
foram recusadas. *Curar a colisão sem este gate faria os três vibrarem.*

A REGRA, decidida pelo usuário entre três opções:

    Só o controle que o JOGO está usando entra em modo háptica.

O usuário recusou «só o jogador 1» pensando no jogo de quatro do amigo do usuário: uma
regra fixa no índice 1 quebraria o co-op. *A regra é uma só, e serve às duas
mesas.*

O SINAL, e ele é universal
==========================

**Quem o jogo tem ABERTO.** Os descritores de um processo são legíveis em
``/proc/<pid>/fd``, e cada ``eventN`` carrega o ``uniq`` do controle no sysfs.
Não depende de saber o nome do jogo, nem de lista de jogos, nem de lançador —
o que atende a ordem de 16/09: *o app é de acessibilidade e não se cura
por caso*.

A DOBRA QUE NENHUMA LEITURA INGÊNUA ATRAVESSA
=============================================

**Com máscara, o jogo não lê o controle físico — lê o VIRTUAL.** Quando um
processo de jogo segura o ``eventN`` de um vpad, o ``uniq`` do nó é o MAC que
o vpad veste, e casar por ``uniq`` físico devolveria "ninguém está jogando" —
o tipo de resposta plausível e falsa que esta casa persegue. Por isso a
tradução virtual→físico entra aqui, e quem responde é o dono da ligação.

**E O GE-PROTON NÃO SEGURA EVDEV DE DUALSENSE NENHUM** (conferência de
26/09/2026, A-HAPTICA-QUEM-JOGA-01). O winebus fecha todo evdev de DualSense —
o físico por estar na lista de ignorados do SDL, o vpad ``0df2`` por
«deferring … to a different backend» — e fica só com o ``hidraw`` (o fonte
``bus_udev.c``, o rastro ``+hid`` do FICTICIO03 de 17/09, e os ``fd`` medidos em
26/09: nenhum ``eventN``, o ``hidraw`` dos vpads). Com máscara DualSense este
sinal sai VAZIO por construção. E o ``hidraw`` não o substitui: o
``winedevice`` segura o de TODOS os vpads, e contá-lo devolveria o espelhado
de 20/09. Este sinal não vota nem quando existe: em 21/09, com o FICTICIO03 de
um jogador, o evdev deixou os QUATRO entrarem em háptica
(A-HAPTICA-QUEM-JOGA-02). Um fd diz o que o processo abriu, não quem
está jogando.

QUEM ALIMENTA O VPAD, E NÃO DE QUEM ELE NASCEU
==============================================

A-HAPTICA-SEGUE-QUEM-ALIMENTA-O-VPAD-01, 25/09/2026. A tradução derivava o
MAC do vpad de cada físico (``vpad_mac``) e comparava — e isso responde de
quem o vpad NASCEU. O posto nasce sem identidade no boot (o piso
``02:fe:00:00:00:01``, que não deriva de ninguém) ou com a do primário de
quando renasceu, e o primário muda embaixo dele sem ele renascer. Medido no
ensaio de queda com os vpads reais, 174 casos (2, 3 e 4 controles; USB, BT
e mista; o posto com o P1, o P2 e o P3; um jogador e todos): a forja errava
138, e em 15 fazia vibrar a mão do P1 que voltou tarde enquanto o P2 ou o P3
dirigia o posto. Quem sabe quem alimenta cada vpad AGORA é o co-op
(``CoopManager.quem_alimenta_cada_vpad``), e a mesma resposta é a que o
rumble do jogo já segue.

**Nada muda sem vpad nem com o vpad ``uinput``.** No Modo Nativo, o jogo que
segura o evdev do físico casa pelo próprio ``uniq``, e o tradutor não decide
nada. Com a máscara Xbox o vpad é ``uinput`` e não carrega ``uniq``: o jogo
que o lê não entra no conjunto, antes e depois desta cura.

AUSÊNCIA É RESPOSTA, E AQUI A RESPOSTA TEM LADO
========================================

Sem ``/proc`` legível, sem jogo identificável ou sem vpad mapeável, a resposta
é o conjunto VAZIO — ninguém entra em háptica. O lado seguro é o silêncio: um
controle que não vibra é uma falta; um controle que vibra sozinho na mão de
alguém é o defeito que o usuário reportou.
~~~~

## O `-W interactive` do mawk (`scripts/storm_watch.sh`, `_escolher_awk`), 08/08/2026

CADERNO-QUE-NÃO-ESCREVE-01: o caderno estava vazio, com a vigia ativa, contra 723 eventos de storm no
journal. O `awk` lê de um cano que nunca fecha (`journalctl -f`), e o gargalo é a ENTRADA do mawk, não a
saída: ele lê com buffer próprio, fora do stdio, então nem `fflush()` nem `stdbuf` o alcançam. Medido:
`mawk '{print; fflush()}'` e `stdbuf -oL -i0 mawk …` escrevem 0 bytes; `mawk -W interactive` escreve na
hora. O gawk recusa `-W interactive`, por isso a escolha é medida em `_escolher_awk`, e o `fflush()` fica
junto para o gawk.

## Os snapshots de bond se movem, não se apagam (`uninstall.sh`), 08/08/2026

CICLO-QUE-PROVA-01: o bloco fazia `rm -rf` por default, e o install recria só o diretório vazio.
Doze snapshots viraram um. Os snapshots são a única rede entre um crash do `bluetoothd` e quatro controles
repareados à mão, então seguem a regra da config: preservados por default (movidos para um destino com
o carimbo da desinstalação, no diretório de modo 700), apagados só com `--purge-config`.

## O limiar conta aparelhos distintos (`scripts/bt_health_watchdog.sh`, `LIMIAR_APARELHOS`), 08/08/2026

VIGIA-QUE-DERRUBA-01: a vigia reiniciou o `bluetooth.service` por nove recusas de um aparelho só (um
8BitDo insistindo depois de perder o bond). Reiniciar o serviço não cria bond nenhum: só derruba quem
estava de pé, e levou junto o `hefesto-bt-agent`, que confirmaria o repareamento. A doença de 21/07, que a
vigia existe para pegar, é o daemon recusando vários aparelhos ao mesmo tempo; dois aparelhos distintos é
o menor limiar que separa as duas leituras.

## o mapa do controle (`interface/pacotes/a13_mapa_do_controle.py`), 20/11/2026

`mapa-do-controle.html`, A-ABA-MAPA-DO-CONTROLE-DO-TODO-01 (15/10/2026). O desenho do
todo (rodadas 2 a 4): o perfil em cima, o DualSense no meio, os botões dos dois lados,
e um seletor por botão que diz no que ele vira (outro botão, mouse ou tecla).

O QUE A TELA É, e de quem é cada coisa:

* **o perfil** (`#perfil`): `nav` é o perfil que está valendo agora, o mesmo que a
  Navegação lê e grava (`Profile.button_actions`); `molde:<chave>` são os quatro
  moldes de `profiles.loader.MOLDES_DE_PERFIL` (o dono dos quatro nomes, iguais aqui e
  na Navegação); `perfil:<nome>` é um perfil do disco que já configura botão; `novo` é
  o perfil em branco. O molde e o novo só viram arquivo no «Guardar», e viram um perfil
  NOVO em «Meus perfis» (o molde é código, não arquivo).
* **o valor de cada botão**: uma de duas coisas, e escolher uma limpa a outra naquele
  botão. «Troca» é `Profile.remapeamento` (o que o jogo recebe, o motor é
  `core/remapeamento_de_botao`); «ação» é `Profile.button_actions` (o que o botão faz
  no computador, o motor é `core/acoes_de_botao`). Os botões que o motor recusa (as
  direções dos analógicos, o toque no touchpad, o PS) aparecem, mas não se trocam.
* **a edição** mora em `_EDITANDO` e só vai ao disco no «Guardar». Larga-se em dois
  pontos, e nunca por tempo: a abertura da página (`_ao_abrir`) e o «Cancelar»
  (`mapa_cancelar`); a janela escondida, o tique parado e um gesto não a perdem.

O que a página lê do aparelho é o botão sob o dedo (`aceso-<peça>`, a leitura do pisca
da Controles), a barra de luz (`luz-cor`) e os chips: um por controle, na cor do
plástico. Os sensores, as luzes e o áudio saíram desta página (moram nas abas
Controles e Iluminação), e os chips «Todos» e «Nenhum» também.

Funções privadas de outras abas usadas aqui, declaradas: a troca de botões e o nome do
botão (`a06_navegacao`), o nome livre e a prioridade do perfil novo (`a10_perfis`). A
alternativa seria a segunda verdade de cada uma, que esta casa persegue.

## o gesto da fita (`interface/hefesto_vivo.py`, `_escolher_na_fita`)

Ele não troca de perfil e não grava no disco do usuário. Só o «Todos» fala com o serviço
(`_devolver_o_alvo_a_todos`, escolha de 23/10/2026); os chips de um controle apontam a aba, e o alvo de saída
do serviço é o «só este» da 08. O registro `("*", …)` é o mesmo coringa do rodapé: a fita mora no `topo.html`,
o esqueleto das dez, e registrá-la por página seria a mesma linha dez vezes.

A aba de um lugar vazio não chega ao gesto (29/10/2026, D-2910-A-ABA-VAZIA-E-SO-O-NUMERO): desde que os
quatro lugares têm aba na Jogar, a aba é só o número, sem `for` e sem `data-gesto`, e o `aba_do_lugar` do
BOOTSTRAP devolve os dois quando um controle chega ao lugar. Por isso a recusa vale para todo `pref` fora da
mesa: escolher calado o primeiro que sobrou é como a tela passa a mostrar um aparelho e a mexer noutro.
CADUCOU em 29/10/2026 a D-2910-A-ABA-DO-LUGAR-VAZIO-ABRE-SEM-RECUSA, do mesmo dia, em que a aba vazia se
clicava e abria a linha fechada, e o gesto devolvia recado em vez de recusar.

A frase vai ao diário da janela desde 13/09/2026 (TELA-CALADA-01: a tarja de rodapé que a mostrava saiu por
pedido, *"em todas as abas da interface"*). Na tela, o clique responde pela piscada (`MS_DA_PISCADA`).

## o exame da Conexões (`interface/pacotes/a08_conexoes.py`, `_exame`), 29/10/2026

O que a docstring dizia quando a Jogar ainda o chamava (o `a01_jogar._do_exame` saiu em 29/10/2026, sem
chamador, com A-PONTE-MORTA-E-O-CONTROLAR-O-PC-SAEM-01):

As linhas do Check-up, em dicionário. **ESTE NOME É CONTRATO.**

A aba Jogar o chama (`a01_jogar._do_exame`): o aviso do cartão da aba sai do MESMO exame desta aba
(*"duas contagens do mesmo fato divergiriam no primeiro achado novo"*). Medido em 01/09/2026: ao
dividir a função em `_conferencias()` + `_itens_da_tela()` o nome `_exame` sumiu, o `except
Exception: return []` do `_do_exame` da Jogar transformou o `AttributeError` em **lista vazia**
e a Jogar parou de emitir `aviso-selo` e `aviso-texto` sem erro algum (acusou o
`test_o_casamento_das_dez`: 7 endereços, piso 9). Renomear função privada de um pacote pode
apagar meia tela de outro, e um `except` largo faz a AUSÊNCIA de dado se ler como "não havia
achado".

**A calada não atravessa** (ONDA5-08-01, 06/09/2026): desde a 08-Q5 a ordem dispensada FICA na
tira desta aba, em cinza, e a filtragem é daqui; sem a filtragem, calar um alarme na Conexões o deixaria
aceso na coluna **Atenção** da Jogar. É aqui e não em `_itens_da_tela` porque a cura cobre TODOS
os chamadores sem tocar arquivo de outra posse: a pintura desta aba chama `_itens_da_tela()`
direto, a 08 continua vendo tudo e a 01 só o que fala (regra paga duas vezes em 05/09).

**A leitura dos controles também não atravessa** (28/09/2026): a Jogar diz esse fato pelo dono
(`painel.aviso_do_grab_dobrado`, mesma condição de `home_actions.aviso_de_grab`); a linha desta
aba só acrescenta a causa.

## `_apply_via_ipc` do `test led` (`cli/cmd_test.py`), 25/07/2026

BUG-CLI-BRIGHTNESS-UNIDADE-01: o `--brightness` do comando é PORCENTAGEM (0-100) e mandava o número cru; o
handler `led.set` valida FRAÇÃO (`0.0 <= brightness <= 1.0`). Dois erros mudos saíam daí: `--brightness 50` era
recusado e o comando caía no aparelho sem dizer nada, e `--brightness 1` passava como `1.0`, isto é, 100%, o oposto
do pedido. A conversão mora no comando porque a unidade amigável é dele: a janela já manda fração (`led_set` da
ponte). O daemon valida e aplica o parâmetro desde a FEAT-LED-BRIGHTNESS-01 (a docstring antiga dizia que ele o ignorava).

## frases_banidas

`src/hefesto_dualsense4unix/interface/frases_banidas.py (docstring do módulo)`. As frases e as palavras que saem da tela.

~~~~text
As frases — e a PALAVRA — que o usuário mandou tirar da tela, num lugar só.

A DECISÃO DE PRODUTO DE 31/08/2026, sobre o aviso do modo nativo. A regra que sobrou é curta e
vale para a interface inteira:

    **NENHUM ALARME SEM MEDIÇÃO.**

As três primeiras frases abaixo alarmavam sobre número que **ensaio nenhum
deste repositório mede**. Não são erro de gosto: uma frase que assusta sem
medir custa a confiança do usuário em todas as outras.

A QUARTA É DE OUTRA FAMÍLIA — 24/09/2026, A-FRASE-DO-RECONECTAR-SAI-01. A QUARTA
não alarma: NARRA o que a tela já mostra. A razão está ao lado da frase, em
:data:`FRASES_BANIDAS`.

POR QUE ESTE MÓDULO EXISTE — e é o OITAVO CONFLITO da leva de 04/09/2026,
achado pela frente da aba 01 e da mesma família dos sete do `O-PO-DECIDE`:

A proibição vivia **só** dentro de `aba01._conferir`, que lê o **HTML
ESTÁTICO** da página gerada. A coluna Atenção, porém, é escrita em **tempo de
execução** — o piloto manda o texto pelo `_json`. Logo quem cumprir a
decisão [01] ao pé da letra (*"o aviso do modo nativo na coluna Atenção"*)
poria a frase banida na tela do usuário **com o gerador VERDE**.

A régua olhava o lugar errado. Agora a lista é uma só, e há duas guardas
lendo-a: a estática (`aba01._conferir`) e a de execução (`hefesto_vivo._json`,
o funil por onde TODO valor passa a caminho do WebView).

O QUE A DECISÃO [01] AINDA PODE TER, e é a leitura de PO de 04/09/2026: a
coluna Atenção pode dizer **o estado medido** — *o modo nativo está ligado, a
Ponte com o jogo está desligada* — porque isso o produto mede e sabe. O que a coluna
não pode é PROFETIZAR consequência que ninguém mediu. A decisão de 31/08
vence a recomendação de 04/09, como venceu nas outras sete.

A TERCEIRA GUARDA — 06/09/2026, ONDA5-01-02, e a guarda lê o **FONTE**:

As duas guardas de 04/09 param a frase na SAÍDA — o HTML já gerado e o valor a
caminho do WebView. Nenhuma das réguas olha de onde a frase VEM, e por isso *"Alguns
jogos derrubam o controle no meio da partida"* sobreviveu uma semana em
`app/actions/home_actions.py` com as duas verdes: nada as fazia olhar para lá.
Pior — uma régua desta casa **exigia que a frase ficasse**, como lápide de si
mesma. Agora `tests/unit/test_a_frase_banida_nao_chega_a_tela.py`
(`test_nenhuma_banida_vive_no_fonte`) varre `app/actions/` e `interface/` pelos
literais e pelos comentários, com duas isenções declaradas: este módulo, que é
o dono da lista, e os comentários de `aba01.py`, onde a lápide de 31/08 mora.

**Três réguas independentes é o desenho desta casa** — o mesmo dos dois portões
de endereço de rádio, e pela mesma razão: cada uma tem um ponto cego que só a
outra alcança.

A PALAVRA ENTROU AO LADO DAS FRASES — 06/09/2026, A-PALAVRA-MESA-SAI-01:

A decisão de 06/09: o problema era o termo «mesa», que as levas anteriores
espalharam pelo layout; o termo sai, entram termos simples para o usuário
comum, e a feature fica.

Uma frase se compara por trecho; uma PALAVRA, não — ``"mesa" in texto`` casa
com *remessa* e com todo nome de campo que a carrega (``mesa-frase``,
``radio-mesa``, ``perfil-da-mesa``). Por isso a lista é uma segunda tupla, com
régua própria: :data:`PALAVRAS_BANIDAS`, casada por borda de palavra.

DUAS LEITURAS, E A DIFERENÇA É O PRODUTO — 06/09/2026,
A-REGUA-DA-PALAVRA-VE-O-PRODUTO-01:

`texto_visivel` lê a página CRUA, que é o que o usuário abre no navegador quando olha
o ensaio. O produto renderiza a mesma página com a folha de usuário do piloto
por cima, e a primeira regra de produto apaga a `.nota` — o bilhete de projeto. Por
isso há :func:`texto_visivel_no_produto`, que pergunta ao dono da folha o que
ele esconde antes de contar. Sem essa separação a régua acusava **34
ocorrências visíveis "em o produto"** onde um Chrome com a folha posta mostrava
**zero**.

**A BORDA IGNORA O QUE ESTÁ COLADO A `-`, `_` ou `.`**, e isso não é detalhe de
regex: é a linha do glossário. `mesa` é nome interno vivo — `mesa_viva.py`,
`app/mesa.py`, `monta.MESA`, `NADA_ACONTECEU_MESA_VAZIA`, `data-campo="mesa-frase"` — e a
sprint diz com todas as letras que *o nome fica*. Quem trocasse identificador
por causa desta lista faria estrago, não cura.
~~~~

## physical_report_reader

`src/hefesto_dualsense4unix/core/physical_report_reader.py (docstring do módulo)`. O espelho do hidraw cru para o pad virtual, e o relógio do mudo (03/11/2026).

~~~~text
Espelho de MOTION: hidraw cru do DualSense físico → vpad uhid (GYRO-01).

Por que este módulo existe
--------------------------
O vpad uhid (máscara DualSense Edge) monta o report 0x01 a partir do evdev do
físico — sticks/botões/d-pad — e deixava a janela de motion (bytes 15..39 do
payload: gyro, accel, sensor_timestamp e os 2 pontos de toque) NEUTRA. Medido
ao vivo (2026-07-19): o físico emite gyro a 250 Hz no USB e, no BT, em RAJADA
(veja "A taxa do rádio é RAJADA", abaixo) — e o nó Motion do vpad emite ZERO:
gyro aiming morto para quem joga pelo hefesto.

A cura é um espelho de report PARCIAL (ARCH-1 do estudo
o estudo «estudo-imu-touchpad-vpad» de 18/07/2026): uma thread
abre um 2º fd SOMENTE-LEITURA no hidraw do físico, extrai VERBATIM a janela
`raw[base+15 : base+40]` de cada report cru (0x01 USB, base 1; 0x31 BT, base 2
com CRC-32 validado — seed 0xA1, o `PS_INPUT_CRC32_SEED` do kernel) e a entrega
em `vpad.forward_motion(window)`. Cópia byte a byte, salvo o peso da mira no giro, e o
`sensor_timestamp` (que o SDL usa como dt de integração do gyro e que o evdev
NÃO expõe) vem de graça. Sticks/botões continuam no caminho evdev endurecido.

O reader é o RELÓGIO: ao abrir o device ele liga `set_motion_streaming(True)`
no vpad — os forwards do poll loop (60 Hz) viram só-cache e cada janela nova
sai na taxa do físico. Ao perder o device (hotplug, BT caiu,
retarget) desliga o streaming: o vpad volta ao delta de 60 Hz com IMU neutra —
fail-safe por construção, nunca um gyro congelado.

Sem teto de taxa (desde 03/11/2026): o BT desta máquina entrega em rajada, com
PICO de ~797 Hz por controle, e toda amostra distinta sai ao vpad. Distinta é
pelo carimbo do sensor (`janela[12:16]`) e pelo valor: a de carimbo ou valor
repetido não sai, e o carimbo zero, do aparelho que não o preenche, separa só
pelo valor. O teto de 250 Hz de 13/08 saiu porque a rajada de k reports em 4 ms
chegava ao jogo como um só (a partida de 02/11 deu 247 e 178 Hz). O preço, ~3.200
escritas/s com quatro pads em co-op, segue a medir no aparelho. As pontas de
cada peça (`lidos`, `pulados_no_ar`, `duplicados`, `entregues`) saem no
`state_full` e numa linha do diário por sessão de jogo.

O teto é uma GRADE DE PRAZO, e isso não é detalhe (GRADE-QUE-NAO-BATIA-01,
19/08/2026): ele pergunta "já chegou o próximo prazo?", nunca "já passou um
período desde a última entrega?". A segunda forma esteve no lugar até 19/08 e
custava 36% das amostras NO CABO — cada entrega carimbava o instante REAL da
chegada, empurrando a referência à frente, e o report seguinte chegava cedo por
essa mesma diferença. Basta a fonte estar um pelo ACIMA do teto (o cabo entrega
250,88 Hz contra 250,0 de cap) para meia amostra cair fora, e a taxa colapsar
para perto da metade. Quem usa sentiu isso como giroscópio aos saltos, com os valores
todos certos. Jogos integram gyro bem em
250 Hz; o timestamp do sensor segue exato em cada janela entregue.

A taxa do rádio é RAJADA, não uma taxa (medido em 11/08/2026)
-------------------------------------------------------------
Este módulo dizia "~765 Hz" para o BT. Aquilo era a média de UMA janela curta,
e a remedição de 11/08/2026 — cinco janelas de 8 a 10 s no mesmo controle, por
duas réguas (o relógio do host e o `sensor_timestamp` do próprio controle) —
mostrou que o rádio não tem "uma taxa". Fonte:
`docs/protocol/driver-hid-playstation.md`, seção "Rádio: variável, em rajadas,
e longe de 1000 Hz" (:740-761 e :902):

* **PICO, dentro da rajada:** o p05 do intervalo é teimosamente 1255 us —
  ~797 Hz instantâneos (:757-758). É este o número que dimensiona o
  /dev/uhid, porque é a taxa que chega quando chega.
* **SUSTENTADO:** não é estável. Caiu de ~334 Hz para ~55 Hz entre duas
  janelas consecutivas de 8 s, sem nada ter mudado; o p95 do intervalo chega
  a 187 ms. A faixa registrada é "entre ~55 e ~392 Hz" (:902).
* **Divergência de RÉGUA, registrada e não resolvida:**
  `docs/protocol/pilha-steam-input-xpad-sdl.md:753` escreve o piso como
  38 Hz — é a régua do controle (janela 4, 38,3 Hz); a de :902 é a do host
  (55,4 Hz na mesma janela). O teto (~392 Hz) é o mesmo nas duas. Quem citar
  um piso, cite junto de qual régua ele veio.

Nenhuma constante mudou por causa desta remedição: o que estava errado era o
número que as justificava, não as constantes. O teto de emissão saiu depois, em
03/11/2026, por outra medida (a nota do reader, acima).

Leitura NÃO reabre a guerra de escritores: a guerra (2026-07-18) é sobre
WRITERS no hidraw; o kernel replica cada input report para TODOS os fds
abertos (fila própria por leitor) — este fd O_RDONLY não rouba nada da
pydualsense nem do jogo, e não gera tráfego novo de rádio/USB.

O clique do touchpad pega carona (TOUCH-CLICK-01)
-------------------------------------------------
O mesmo report cru carrega, no byte de botões `payload[9]`, o
`DS_BUTTONS2_TOUCHPAD` — o clique do touchpad. Ele NÃO viajava: a janela
espelhada começa no byte 15, e o conjunto de botões que o caminho do jogo
repassa (`dispatch_gamepad`, `CoopManager.forward_all`) vem do nó evdev
PRINCIPAL, cujo `BUTTON_MAP` não tem touchpad. Quem produz os nomes
`touchpad_*_press` é o `TouchpadReader`, que lê o nó SEPARADO e cujo consumidor
é o teclado virtual — o jogo nunca via o botão acender.

Este reader passou a extrair também esse bit e a entregá-lo em
`vpad.forward_touchpad_click(bool)`, por BORDA. A escolha do lugar é o
requisito: o reader é POR JOGADOR (o do P1 nasce em
`daemon/subsystems/gamepad.py:start_motion_reader`, os do co-op em
`CoopManager._start_player_motion_reader`) e vive com o daemon — não com a
janela. O leitor por controle do `daemon/sensor_hub.py` é sob demanda da aba
Status, então amarrar o clique a ele faria o botão do jogador 2 depender de a
janela do Hefesto estar aberta.

O fone e o microfone pegam a mesma carona (JACK-QUE-NAO-LIGOU-01)
----------------------------------------------------------------
O byte 53 do payload (`status[1]`) diz ao jogo se há fone plugado no controle,
se há microfone e se ele está mudo. O vpad tinha o `forward_jack` desde 02/08
e ele NUNCA foi chamado — a sprint `2026-08-03-ENTREGA-QUE-NAO-LIGOU-01` já o
tinha declarado órfão, e seis dias depois continuava com zero referências. Pior:
mesmo fiado ele não emitiria, porque escrevia o cache e não chamava
`_emit_if_changed`. Os dois defeitos foram curados em 09/08/2026 — o chamador é
este reader, pela mesma razão do clique: o byte mora no report cru, fora da
janela de motion, e o reader é por jogador e vive com o daemon.

E a bateria, que é o mesmo defeito com 25 dias a mais (BATERIA-QUE-NAO-CHEGOU-01)
--------------------------------------------------------------------------------
O byte 52 diz ao jogo quanta carga o controle tem. O `forward_battery` do vpad
nasceu em 15/07 (`69951a7`) e nunca teve um único chamador em `src/` — e a
consequência estava escrita na docstring dele desde o primeiro dia: *"o vpad
anuncia 5% descarregando para sempre e o jogo mostra alerta de bateria fraca num
controle cheio"*. Ele tinha também o segundo defeito do jack, numa forma mais
sorrateira: chamava `_emit_if_changed()` **sem** `from_reader=True`, e o gate do
`_motion_streaming` — que está LIGADO exatamente quando há reader, o caso normal
— engolia a emissão. Fiado sem isso, ele continuaria não chegando ao jogo.

Nada aqui toca o cursor: o clique é um BIT no report do vpad, não um evento de
mouse. O descarte do movimento do dedo para o cursor enquanto o vpad está de pé
(`daemon/subsystems/mouse.discard_touchpad_motion`) e a exclusão do nó do vpad
do libinput (`assets/76-dualsense-touchpad-libinput-ignore.rules`) seguem
intocados — é o `TouchpadReader`/`UinputMouseDevice` que mexem em cursor, e
este módulo não fala com nenhum dos dois.

A peça muda leva o repouso ao jogo (O-PAD-VIRTUAL-SOLTA-O-QUE-O-FISICO-MUDO-SEGURAVA-01)
-----------------------------------------------------------------------------------------
Em 02/11/2026 a entrada do rádio do P2 emudeceu sete vezes em 198 s (de 1,09 s a 3,14 s;
86 vezes no dia, a maior de 12 s), e o pad segurava no jogo o último report. Passado
`REPOUSO_DO_MUDO_S` sem report válido, o leitor declara a peça muda uma vez: o pad uhid
recebe `soltar_por_mudo` (centro, botões soltos, giro zero, a última aceleração), e o laço
(`dispatch_gamepad`, `CoopManager.forward_all`) pergunta `a_peca_calou` e não reescreve o
estado guardado; no Xbox o leitor nasce só para este relógio, e o laço manda o centro pelo
`forward_analog` e pelo `forward_buttons`. O primeiro report válido desfaz o mudo.

O número: o p95 do intervalo do rádio é 187 ms (`dualsense-referencia-canonica.md` §5), e
duas vezes ele dá 374 ms; o piso é 0,4 s, no cabo e no rádio. O maior intervalo de um rádio
são em 10 min nunca foi medido, e é a medida que confirma o piso no aparelho.
~~~~

## `_escolhido` da aba Perfis (a10_perfis.py)

A escolha deixa de valer quando o perfil sai do disco (apagado por fora, renomeado, `HEFESTO_VARIANTE` trocado): sem a queda, "Voltar à de ontem" miraria arquivo inexistente. Sob o `pytest`, `load_all_profiles()` devolve `[]` (a `conftest.py` liga `HEFESTO_DUALSENSE4UNIX_SKIP_PRESET_SEED=1`), o `ativo` nunca está nos nomes e nada é gravado. Em 06/11/2026 a linha passou a seguir o ativo que muda: abrir um jogo troca o perfil, e a linha velha deixava o editor em outro perfil.

## `Daemon.gravar_o_modo_escolhido` (lifecycle.py)

O modo que o usuário escolheu vai ao perfil ATIVO. Devolve o nome, ou None.

O-MODO-SE-GRAVA-ONDE-ELE-MUDA-01 (29/09/2026): QUEM TROCA O MODO GRAVA O
MODO. A escolha feita pelo chip da aba Jogar era gravada pela janela,
depois da resposta: com quatro controles a troca leva ~2,9 s, a janela
desiste aos 2,0 s, e o modo nunca chegava ao perfil — o Freestyle
seguiu em Xbox depois do «Sony DualSense» das 01:43 de 29/09. O PS + R3
gravava no daemon, e o cartão também. Agora há um escritor só, aqui, e
os três setters do modo o chamam depois do aparelho, só quando a porta
diz que é escolha do usuário (`grava_o_modo`).

O perfil é o de :func:`manager.nome_do_perfil_que_grava` (o ativo: com o
Freestyle ligado, o Freestyle; desligado, o do jogo que vale ou a
escolha do usuário; «sem escolha», nenhum), e a regra da seção é a do dono,
:func:`manager.secao_do_modo_com_o_caminho`: o caminho e a máscara vão em
par (D-2710-O-MODO-E-UM-SO-PARA-TODOS-OS-CONTROLES), e nada mudou, nada se
grava. `porta` vai ao `profile_salvo`.

`mouse_ligado` (O-MOUSE-SEGUE-A-NAVEGACAO-01): a entrada na Navegação
grava, na MESMA gravação, o ``mouse.enabled`` que o usuário deixou de pé,
pela regra do dono (`manager.secao_do_mouse_da_navegacao`), com as
velocidades vivas quando o perfil não tinha a seção.

O CARIMBO VAI JUNTO (O-CARIMBO-DA-PONTE-SEGUE-A-ESCOLHA-DO-USUARIO-01,
03/10/2026): o daemon passa o jogo que vale (o appid do wrapper vivo, o
mesmo que a escada usa) e o Steam Input dele (a allowlist que a escada
lê), e o escritor carimba a ponte com `POR_ESCOLHA_DO_USUARIO` quando o perfil
que grava é a regra desse jogo. A autoridade de exibição não entra: a
escolha pela janela acontece com a janela do Hefesto em foco.

A GRAVAÇÃO NÃO RODA NO LAÇO: vai ao fio único do perfil, na ordem dos gestos, sob a
trava de `mudar_o_perfil`. No fio do laço o gesto não espera o disco e devolve ``None``;
fora dele, espera e devolve o nome.

NUNCA LEVANTA: o aparelho já trocou, e um `.json` ilegível não pode
transformar a troca em recusa.

## A varredura dos endpoints órfãos (`integrations/endpoint_de_haptica.py`, `varrer_endpoints_orfaos`)

O resto de sessão anterior não é inofensivo: ele entra na lista de saídas de som com o mesmo
nome do endpoint bom, e o jogo que procura o alto-falante do DualSense pode achar o morto. Os
nomes de antes caem na primeira volta depois do install: o endpoint por lugar (``LUGAR<n>``, de
28/09 a 02/10) e o por rabo de endereço (``HEFESTO<6 hex>``, até 28/09) não são de aparelho
nenhum, e a varredura lê todo nó desta casa, não só os de nome novo.

O nó de um aparelho da mesa fica enquanto a âncora pode ser a porta dele (19/11/2026,
D-1911-O-NO-DA-MESA-ESPERA-A-PORTA-PARA-SE-ADOTAR): na subida com o jogo aberto, o gadget
ainda não montou, e derrubar o nó destruía o sink em que o jogo escrevia (28 de 33 subidas em
três dias, nenhuma adoção); o ``iniciar`` o adota quando a porta monta (D-0810). A âncora
emprestada e a porta de outro aparelho seguem caindo, porque nunca se adotam (D-1410).

O «Importar» do rodapé (docstring de `rodape.importar`, levada para cá em 25/11/2026). O seletor é do
sistema e por isso vem injetado: o WebView não abre `FileChooserDialog` e a página não alcança o disco; quem o
abre é o piloto, que é GTK, o pacote segue puro e a régua o prova com um dublê. A validação é a do produto, o
mesmo esquema pydantic que o `footer_actions.on_import_profile` usa: o JSON que não é perfil é recusado antes de
tocar a pasta, com o erro do pydantic na frase. O conflito de nome não sobrescreve; até 25/11/2026 o novo entrava
como `nome-2.json` com o mesmo `name` dentro, e o resto do produto, que acha o perfil pelo slug do `name`, ia ao
arquivo errado (D-1911-O-IMPORTADO-DE-NOME-REPETIDO-GANHA-NOME-PROPRIO): hoje o `name` muda junto, pelo
`loader.nome_livre`. Depois de gravar, a volta (`perfil.a_volta_do_perfil`, 02/10/2026) é a do «Salvar»: todo botão
do rodapé que grava perfil termina igual (resposta 44 da O-APLICAR-E-O-SALVAR-JA-ATUALIZAM-01).

## steam_launch_options (docstring do módulo)

`src/hefesto_dualsense4unix/integrations/steam_launch_options.py (docstring, levada para cá em 28/11/2026)`. O texto que a docstring tinha antes de virar contrato, sem corte:

~~~~text
Launch Options da Steam: string do wrapper + migração do veneno legado.

DEDUP-04/DEDUP-05 (sprint 2026-07-16-sprint-dedup-sem-launch-option.md) e
UX-04/UX-05 (sprint autoswitch-e-launch-options): a desduplicação deixa de ser
uma env ESTÁTICA colada por jogo e vira o wrapper `hefesto-launch %command%`
— string CONSTANTE que decide as envs NA HORA consultando o daemon via IPC.

Este módulo concentra:

1. A string constante do wrapper (`WRAPPER_LAUNCH`) — consumida pelo botão
   "Copiar opções para os jogos" da GUI (`compose_launch`) e pela migração. A constante
   degrada sozinha: se o wrapper não existir no caminho, o `sh -c` cai em
   `exec env "$@"` e o jogo abre do mesmo jeito (pior caso: controle
   duplicado, nunca zero controles nem launch quebrado).
2. A MIGRAÇÃO do veneno persistido no `localconfig.vdf` (a variante de ondas
   anteriores com `SDL_GAMECONTROLLER_IGNORE_DEVICES=0x054c/0x0ce6` esconde o
   único controle quando o vpad degrada — "em BT nada funciona", provado ao
   vivo). `--migrate` troca as linhas envenenadas pela chamada do wrapper;
   `--strip` (uninstall) remove o nosso trecho — novo E legado — deixando o
   resto intacto.
3. A APLICAÇÃO em massa (`--apply`, `apply_wrapper_to_all_games`): põe a
   chamada do wrapper em TODOS os jogos do bloco `apps`, inclusive nos que
   nunca tiveram LaunchOptions. É o que o botão "Aplicar aos jogos da Steam"
   da GUI faz e — desde a JOGO-COMPLETO-01/E4 — o que o `install.sh` faz sem
   flag: a migração sozinha não põe NADA numa instalação limpa (não há veneno
   legado a migrar), e sem o wrapper as envs que o projeto materializa nunca
   são exportadas — todo jogo enxerga dois DualSense.

Decisões herdadas da revisão adversarial (não relaxar):

- "Nunca clobberar" vale só para opções genuinamente do usuário (MANGOHUD
  etc.): essas são preservadas e continuam funcionando porque o wrapper
  termina em `exec env "$@"` — `VAR=VAL` pré-existente vira argumento do
  env(1), nunca um comando a executar.
- O strip NUNCA caça `SDL_JOYSTICK_HIDAPI=0`/`PROTON_ENABLE_HIDRAW=1`
  soltos: só em linhas que contenham a assinatura do IGNORE (o primeiro é
  fix comum de controles de terceiros; o segundo é o enabler do hidraw).
- `__GL_SHADER_*` é preservado byte a byte no strip do uninstall (não é
  veneno); na MIGRAÇÃO ele sai da linha envenenada porque o wrapper repõe o
  preload via arquivo de env materializado.
- Steam aberta => recusa com mensagem honesta (a Steam regrava o vdf ao
  sair e pisaria a edição). `--stop-steam` (install/uninstall) fecha e
  reabre com o mesmo fluxo do precedente `scripts/disable_steam_input.sh`.
- Steam Flatpak/Snap: a MIGRAÇÃO não escreve o wrapper (o caminho do host
  num vdf cuja sandbox não enxerga o wrapper quebraria o launch) mas ainda
  REMOVE o veneno legado — pular o vdf por completo o deixaria gravado para
  sempre; o strip é sempre permitido (remover é seguro).

Módulo 100% stdlib DE PROPÓSITO: o uninstall.sh o executa como script
avulso (`python3 src/.../steam_launch_options.py --strip`) depois de o
.venv já ter sido removido.

~~~~

Nota de 28/11/2026 (A-STEAM-EM-FLATPAK-OU-SNAP-RECEBE-O-ATALHO-E-O-PROTON-01): o motivo do DEDUP-04 caducou. O atalho
não leva o caminho do host: o prefixo lê `$HOME/.local/share/hefesto-dualsense4unix/bin/hefesto-launch` e, sem ele, cai em
`exec env "$@"`, então o vdf da caixa recebe o atalho sem quebrar o lançamento. Dentro da caixa o `$HOME` é a casa da
caixa, e o `steam_em_caixa.preparar` leva o wrapper para lá (e, no Flatpak, o soquete do serviço pelo override). Só o
Snap cujo perfil do AppArmor não cita o serviço segue de fora: nele a migração só remove o veneno legado e o apply o pula
com o motivo `sandbox`.

## steam_launch_options.apply_wrapper_to_all_games

`src/hefesto_dualsense4unix/integrations/steam_launch_options.py (docstring, levada para cá em 28/11/2026)`. O texto que a docstring tinha antes de virar contrato, sem corte:

~~~~text
Aplica o wrapper a todos os jogos dos localconfig.vdf elegíveis.

    PATH-06 item 2 (a via em-massa consentida do botão "Aplicar aos jogos da
    Steam"): SOMENTE com a Steam fechada (mesmo gate de processo do
    migrate/strip — a Steam viva regrava o vdf ao sair e a edição seria
    perdida; com um JOGO aberto nem se cogita). vdf sandbox (Flatpak/Snap) é
    pulado inteiro: o wrapper do host é invisível lá dentro (DEDUP-04).

    ``excluir``: os appids do `jogos_sem_wrapper.txt` (SENTINELA-WRAPPER-01).
    O `main()` os lê e passa por default — inclusive no passo sem flag do
    install —, para que "não quero o wrapper neste jogo" sobreviva ao próximo
    `./install.sh` em vez de ser desfeito por ele.

    Retorna ``{"applied": [...], "skipped": [...], "errors": [...]}`` — cada
    item é ``{"vdf": ..., "appid": ..., "reason": ...}`` (``reason`` vazio nos
    aplicados). Backups ``.bak.hefesto-launch-<ts>`` ao lado de cada vdf
    tocado, como o ``process_vdf``.

~~~~

Nota de 28/11/2026: o pulo do vdf da caixa caducou com o DEDUP-04 (a nota da docstring do módulo, acima); hoje
só o Snap que não deixa o serviço entrar é pulado, com o motivo `sandbox`.

## wlr_toplevel (docstring do módulo)

`src/hefesto_dualsense4unix/integrations/window_backends/wlr_toplevel.py (docstring, levada para cá em 28/11/2026)`. O texto que a docstring tinha antes de virar contrato, sem corte:

~~~~text
Backend wlr-foreign-toplevel-management via `wlrctl` CLI.

Cobre o bloco wlroots: Sway, Hyprland, niri, river.

**Não cobre o COSMIC** (medido com `wayland-info` em 02/09/2026): o cosmic-comp
0.1 não publica o `zwlr_foreign_toplevel_manager_v1`, e o `wlrctl` responde
*"Foreign Toplevel Management interface not found"*. Quem cobre o COSMIC é o
`cosmic_toplevel.py`, pelo `zcosmic_toplevel_info_v1`.

O protocolo `wlr-foreign-toplevel-management-unstable-v1` é suportado pelos
compositors wlroots. `wlrctl` é um CLI pequeno que conversa com o compositor via esse protocolo —
mais simples que embutir `pywayland`. O `wlrctl` 0.2.2 (o do apt) não tem `--json` nem
`--state`: o filtro é o `state:active` do matchspec, e cada janela sai em texto, uma linha
`app_id: título`.

Disponibilidade do `wlrctl`:
  - Arch:          `pacman -S wlrctl`.
  - Fedora:        `dnf install wlrctl` (COPR em versões antigas).
  - Ubuntu/Debian: Ubuntu 24.04+ tem no universe; versões antigas precisam
                   AUR-like via `cargo install wlrctl` ou PPA.

Se o binário não está no PATH ou não responde, `get_active_window_info`
retorna `None` e o caller (autoswitch via cascade) degrada silenciosamente.

~~~~

## window_detect (docstring do módulo)

`src/hefesto_dualsense4unix/integrations/window_detect.py (docstring, levada para cá em 28/11/2026)`. O texto que a docstring tinha antes de virar contrato, sem corte:

~~~~text
Detecção de janela ativa com seleção automática de backend.

`detect_window_backend()` escolhe o backend adequado conforme as variáveis
de ambiente do compositor:

  WAYLAND_DISPLAY + DISPLAY  → _XlibComCosmicBackend (XWayland + Wayland nativo)
  WAYLAND_DISPLAY sem DISPLAY → _WaylandCascadeBackend (cosmic → wlrctl → kwin)
  DISPLAY sem WAYLAND_DISPLAY → XlibBackend
  Nenhum                      → NullBackend    (loga autoswitch_compositor_unsupported)

Função `get_active_window_info()` mantém compatibilidade com a API legada de
`xlib_window.py`: retorna `dict[str, Any]` com chaves `wm_class`, `wm_name`,
`pid`, `exe_basename`.

O `CosmicToplevelBackend` cobre o COSMIC por `zcosmic_toplevel_info_v1`; o
`WlrctlBackend` cobre o bloco wlroots (Sway, Hyprland, niri, river) via
`wlr-foreign-toplevel-management-unstable-v1`; o `KWinBackend` cobre o KDE pelo
D-Bus do KWin. O GNOME (Mutter) não tem canal sem extensão do Shell: fica sem leitor
de janela nativa (`sem_leitor_de_janela_nativa`). O xdg-desktop-portal não tem
pergunta de janela ativa, e a cascata não pergunta a ele.

O `wlrctl` não cobre o COSMIC (medido com `wayland-info` em 02/09/2026): dos 58
globais que o cosmic-comp 0.1 publica, o `zwlr_foreign_toplevel_manager_v1` não
é um, e o que fala de janela é o `zcosmic_toplevel_info_v1` (versão 3). Por isso
o `CosmicToplevelBackend` vem primeiro na cascata.

JANELA-WAYLAND-CEGA-01 (02/09/2026): em XWayland, o backend deixa de ser só o
`xlib`. Ele continua PREFERIDO — é o único que resolve `exe_basename` —, mas
quando ele não enxerga (um app Wayland nativo em foco: `sem_foco_x`), a leitura
passa para o `cosmic`, em vez de virar `unknown`. Medido na sessão do usuário: com o
Chrome/Wayland em foco, o produto lia `wm_class="unknown"` e o
`zcosmic_toplevel_info_v1` lia `google-chrome`, no mesmo instante.

~~~~

## proton_pin.pino_que_vale_ou_motivo

`src/hefesto_dualsense4unix/integrations/proton_pin.py (docstring, levada para cá em 28/11/2026)`. O texto que a docstring tinha antes de virar contrato, sem corte:

~~~~text
``(nome, motivo)``: o pino que vale e por que não se conferiu (``""`` se conferiu).

    O nome é o MAIS RECENTE instalado que passa na ficha.

    22/10/2026, decisão de produto: é sempre a versão mais recente do Proton, desde que cumpra
    os pré-requisitos, e só a nova se usa. Os pré-requisitos são a ficha de qualificação
    (:func:`qualificar_proton.ficha`, contra a do `proton-pin.conf` quando está no disco), e
    nenhuma rodada que rodou a reprovou. Só conta versão do GE-Proton que está em ``compat_dir``
    e é mais nova que a do conf; nada vem da rede. Sem candidata vale a do conf. Se a conferência
    quebra (pasta que não se lê, ficha que falha), vale a do conf e o motivo diz o que quebrou:
    quem mostra o pino ao usuário (o relatório, o doctor) avisa que não conferiu as versões
    instaladas em vez de dar o do conf como certo. Nunca levanta.

~~~~

## Cortes de docstring

A docstring de mais de dez linhas volta ao contrato (D-1310-A-DOCSTRING-ACIMA-DE-DEZ-LINHAS-SO-DESCE) e o texto cortado fica no git. Uma linha por arquivo, com a data do corte.
- 29/11/2026, `tests/unit/test_o_botao_de_ligar_funciona_e_se_lembra.py`: 1 docstring(s), de 53 para 2 linhas; o texto anterior está em `git log -p -- tests/unit/test_o_botao_de_ligar_funciona_e_se_lembra.py`.

## A catraca da dívida do mapa (`tests/unit/test_o_mapa_separa_divida_de_decisao.py`), 30/11/2026

`TETO_DA_DIVIDA` subiu de 20 para 22, e não por dívida nova: a linha `plataforma.porta.sistema_som@dualsense` entrou no
mapa com os dois lados em `divida` (a porta das extensões oferece o tópico `sistema.som` e nada o publica). A dívida já
existia no produto; o mapa passou a admiti-la. Quem a tira é a sprint
O-HEFESTO-MEDE-O-SOM-DO-COMPUTADOR-E-O-PUBLICA-NO-SISTEMA-SOM-01, que devolve o teto a 20 no mesmo commit em que a
célula deixa de ser `divida`.

## o relógio do mudo do controle de fora (`core/evdev_reader.py`, `daemon/subsystems/coop.py`)

O DualSense calado repousa pelo `PhysicalReportReader` do hidraw. O Pro Controller e o 8BitDo não têm hidraw para ele:
com o rádio mudo e o nó vivo, o pad ficava no último estado e o analógico inclinado seguia andando. O relógio deles é o
nó de movimento (« (IMU)» do `hid-nintendo`), que publica um pacote por relatório de estado, com o `MSC_TIMESTAMP`
mudando sempre: o silêncio dele é o do enlace, não o de uma mão parada.

`MotionSensorReader.mudo` usa o mesmo piso do leitor do hidraw (`REPOUSO_DO_MUDO_S`). Só declara mudo quem já falou
desde que o nó abriu: nó fechado, sem IMU ou sem o primeiro pacote é «não sei», e o pad segue como sempre seguiu. O
relógio mora no jogador (`relogio_do_mudo`), não no `motion_reader`, para o giro do de fora não alimentar o que lê o
`motion_reader`; vale para o pad próprio e para o do P1 emprestado. O pad uinput vai ao centro pelo
`o_pad_da_peca_muda_repousa`; o do uhid e do gadget só repousa pelo próprio `soltar_por_mudo`, que
`_o_de_fora_calou_ou_voltou` chama uma vez por virada (e `voltar_do_mudo` na volta). O nó que ainda não existia quando o
de fora sentou é procurado de novo a cada 10 s: o 8BitDo em X-input nunca o terá, e a pergunta custa uma leitura do
sysfs a cada tanto, não a cada tique.

O sensor Desligado faz o `SensorHub` segurar o nó de movimento (`EVIOCGRAB`), e o leitor que segura é o único que
ouve: o relógio do de fora ouviria só silêncio e repousaria um controle vivo. Enquanto o `REGISTRO` diz Desligado ou o
hub segura o nó (`grab_do_movimento`), o relógio fica surdo (`_o_hub_segura_o_no_de_movimento`): responde «não sei» e
esquece o silêncio (`esquecer_o_silencio`), para a volta do sensor não virar mudo antes do primeiro pacote.

## test_o_seletor_do_lancador_so_abre_com_o_nome_dito

`tests/unit/test_o_seletor_do_lancador_so_abre_com_o_nome_dito.py (docstring do módulo)`. A medida de 29/11/2026 e a
metade da sprint que não coube.

~~~~text
MEDIDO EM 29/11/2026, antes da cura: `procurar_o_arquivo` abria o seletor do sistema e só
depois `_guardar_onde_ele_esta` recusava «Diga como ele se chama…», e a escolha do arquivo
se perdia. Pelo botão global `_PARA_QUEM` fica vazio: o seletor abria, e a recusa vinha
depois. A segunda metade da sprint (devolver o caminho escolhido ao campo `lanc-novo-alvo`)
não cabe: o campo é `data-linha`, entrada de quem digita, e a pintura só escreve `data-campo`.
Em 30/11/2026 a frase da recusa saiu da dica do campo do nome
(D-3011-A-RECUSA-SO-PISCA-TAMBEM-NO-NOME-DO-LANCADOR); fica o foco.
~~~~

## test_o_ps_acende_pelo_glifo_e_nunca_pelo_alvo

`tests/unit/test_o_ps_acende_pelo_glifo_e_nunca_pelo_alvo.py (docstring do módulo)`. A medida de 30/11/2026.

~~~~text
MEDIDO EM 30/11/2026, antes da cura, no piloto oculto num lar de mentira: com nada apertado
nada acende; apertar o PS na janela «Testar o controle» pintava o círculo `sem-tinta` do grupo
do PS (33 × 32 px) de lilás, com o centro 1,7 px à esquerda e acima do glifo (36 × 29 px), e o
disco ficava aceso depois de soltar (o visto). Com cor de plástico no desenho, a regra da cor
vence o lilás do visto em toda peça com `fill`, e pula só o `fill="none"`: o PS era o único
botão pintado. O brilho do acionador no PS caía no mesmo grupo, sem nada visível dentro.
~~~~

## test_as_pecas_do_controle_desenhado_em_toda_pagina

`tests/unit/test_as_pecas_do_controle_desenhado_em_toda_pagina.py (docstring do módulo)`. A medida de 30/11/2026.

~~~~text
MEDIDO EM 30/11/2026, com a cura do PS (98ba4a932) já costurada, no WebKit fora da tela, nas
sete páginas publicadas com o DualSense desenhado (04, 05, 07, 08, calibrar-sensores, a janela
do modo imersão e o mapa do controle): 13 desenhos à vista, 20 peças cada. Em repouso nada
acende e nenhum alvo de clique se pinta; nos 58 gestos (o visto do teste e o brilho do
acionador da 08, o controle vivo da 07 e da imersão, a linha do mapa, no «on» e no «pisca»)
acende só a peça do gesto e tudo volta ao apagar. Os desenhos do controle desligado (P3 e P4
da 04, 05 e 08) não aparecem; na 04 a regra do desligado pinta o alvo do PS de cinza, sem
efeito na tela.
Os glifos, medidos com cada desenho aberto em 1160 px (no tamanho da página o texto do desenho
de 60 px da calibração se arredonda: o L1 e o L2 davam caixa vazia e a régua os pulava, e os
analógicos variavam 7 px de um desenho para outro): símbolos a menos de 1 px do furo; os
analógicos 1,6 a 1,8 px acima; o triângulo 4,7 px acima (o centro ótico); as letras dos
ombros até 6,7 px acima, no desenho do controle vivo e do mapa; o PS a 3,6 e 3,4 px do alvo
nos desenhos em que o glifo é o botão. Ao lado de propósito: as setas do direcional 15 a 16 px
rumo à ponta, o Create e o Options 30 px acima, o mudo 24,5 px abaixo. A tolerância de 8 px
morde: o L1 da calibração 9 px ao lado reprova, 7 px passa.
~~~~

## test_a_recusa_chega_ao_cartao e o leitor do estado

`tests/unit/test_a_recusa_chega_ao_cartao.py` e `tests/unit/roteiro_no_relogio.py`. A medida de 01/12/2026.

~~~~text
MEDIDO EM 01/12/2026: o roteiro anda no relógio de mentira, e o `LeitorDoEstado` lê a mesa num
fio próprio, na parede. Sob a carga do fecho (parte 17 de 30/11) o relógio andava os 2,3 s da
saída do controle antes de o fio trazer a mesa nova, e a régua reprovava com «a mesa do piloto
não trocou de dono»; sozinha, 12 passed. Com cada leitura atrasada em 0,5 s de parede, a
reprovação vinha em 3 de 3 corridas. A cura está no instrumento: cada leitura da régua demora
`LEITURA_LENTA_S` de propósito, e o roteiro espera o leitor (`esperar_o_leitor`) a cada troca
de mesa; sem a espera, a régua reprova em toda corrida, e não só sob carga.
~~~~

## test_o_gesto_que_grava_espera_o_disco_na_ponte

`tests/unit/test_o_gesto_que_grava_espera_o_disco_na_ponte.py` e `app/ipc_bridge.py`
(`METODOS_QUE_GRAVAM_O_PERFIL`, `PRAZO_DE_QUEM_GRAVA_S`). A medida de 01/12/2026.

~~~~text
MEDIDO EM 01/12/2026: o `IpcServer._dispatch` só responde depois que a gravação do pedido chega
ao disco (`_o_perfil_em_dia`), e a ponte da janela esperava 250 ms (`TETO_PADRAO_S`, o prazo de
uma leitura) por todo método fora de `TETOS`. Na mesa de quatro controles, cinco gestos da
janela chamam `fsync` duas vezes antes de responder (`rumble.motores.set`, `sensor.set`,
`mira.set`, `perfil.analogicos.set`, `perfil.ativacao.set`; o `profile.switch` já tinha prazo
próprio). Na máquina medida, um `fsync` de 4 KB no disco da pasta pessoal custa 224 ms na
mediana e 2,9 s no pior (n=15). No diário do serviço, o `rumble.motores.set` gravou em 744 ms
e a janela, com o prazo vencido no mesmo segundo, recusou o gesto com «o Hefesto não está
rodando»; o gesto tinha valido. O prazo de quem grava é o da troca de perfil, que grava o mesmo
arquivo. A régua roda cada gesto no `_dispatch` real e conta os `fsync`: quem grava tem o
prazo, e quem está na lista grava de fato.
~~~~

~~~~text
NOTA DE 01/12/2026, A CURA NA ORIGEM: o prazo maior é contorno (a janela ainda esperava o disco
girar a cada gesto). O `escrever_inteiro` com gesto em curso (`gesto_de_agora`, que o IPC, a
janela e a porta dos mods marcam) troca o arquivo na hora e entrega o `fsync` ao fio da
durabilidade (`FIO_DA_DURABILIDADE`), um só, na ordem das trocas, drenado por `esperar_a_fila`
(a parada do serviço e o `atexit`). O arquivo novo já é o que todo processo lê e sobrevive à
queda do serviço; só a queda da máquina no intervalo até o `fsync` o expõe. O perfil, o
histórico dele e o `maquina.json` adiam sempre (o fio do perfil não herda o contexto do
gesto). No disco medido (ext4, `--basetemp` nele, 5 voltas), os cinco gestos: antes p50 19 a
97 ms e máx. 173 a 862 ms com 2 `fsync` na resposta; depois p50 4 a 34 ms e máx. 5 a 38 ms,
0 `fsync` na resposta. A régua conta o `fsync` fora do fio da durabilidade e as trocas de
`.json`; a mordida (o adiamento desligado) reprova os cinco e o `profile.switch`.
~~~~

~~~~text
NOTA DE 01/12/2026, O GESTO SEM DISCO (O-GESTO-SEM-DISCO-TEM-PRAZO-DE-GESTO-01): `led.set`,
`trigger.set`, `trigger.reset`, `led.player_set`, `led.player_brightness_set` e `rumble.set`
não gravam e seguiam com 0,25 s; com o laço do serviço parado (p50 1,2 s no diário), a janela
recusava o que o serviço aplicava depois. A lista sai do registro do serviço: só a pergunta
(`PERGUNTAS`) e o arrasto (`ARRASTOS`) têm `TETO_PADRAO_S`; todo outro método tem
`PRAZO_DO_GESTO_S` (3,0 s) ou o teto próprio. Antes, 40 dos 73 métodos do registro tinham
0,25 s; depois, 10. O censo do fio do GTK: o gesto, o coração e a largada da troca de aba
andam na fila do controle, o vivo e os externos num fio próprio; no fio do GTK só a largada da
saída (depois do laço) e o `_relatar` do instrumento. Mesmo assim, no laço da tela
(`no_laco_da_tela`) o prazo volta a `TETO_PADRAO_S` e o desfecho é mudo. Com o serviço que
responde em 1,2 s, antes os seis eram recusados; depois, nenhum.
~~~~

## LeitorDoEstado

`src/hefesto_dualsense4unix/interface/hefesto_vivo.py (docstring de LeitorDoEstado)`. O número
de 14/09 que a docstring guardava, movido em 01/12/2026 para o texto da classe caber no volume.

~~~~text
O NÚMERO, medido no diário da interface (`interface.log`, a sessão de 14/09):

========  ======  ==========  ===========
aba       lentos  IPC médio   IPC pior
========  ======  ==========  ===========
01-jogar     244      568 ms     6.016 ms
02-controles  55      929 ms     2.665 ms
09-sistema     7      678 ms     2.002 ms
========  ======  ==========  ===========

612 tiques lentos numa sessão, e em 457 deles o IPC é **80% ou mais** do
custo. Seis segundos de janela morta é o que se chama de travar.
~~~~

A docstring inteira de 15/09/2026, movida em 06/12/2026 (A-JANELA-QUE-NINGUEM-OLHA-PARA-01)
para o texto da classe caber no volume:

~~~~text
O `state_full` lido FORA do laço do GTK — A-TELA-QUE-TRAVA-01, 15/09/2026.

A QUEIXA DE USO, com os dois controles na mesa: algo muito estranho
travava a interface do app como um todo.

A CAUSA JÁ ESTAVA ESCRITA DENTRO DO PRÓPRIO TIQUE, na A-TELA-SAMBA-01 de
03/09: *"as DUAS VIAGENS de IPC do começo deste método são SÍNCRONAS — as duas
seguram o laço do GTK inteiro"*. O que aquela leva fez foi PULAR o tique
seguinte, que encurta a fila e não desbloqueia nada: enquanto o
`estado_do_daemon()` não volta, o laço do GTK não roda, e a janela inteira
— rolagem, clique, `:hover`, o cursor de texto — fica parada.

O número medido (14/09) mora em docs/research/o-porque-dos-modulos.md.

A CURA É DE FORMA, e não de velocidade: a leitura passa a um fio próprio,
que lê na mesma cadência de antes (uma por tique) e deixa a resposta num
escaninho. O tique pega o que está lá e segue — **nunca espera**. Um daemon
que demore seis segundos deixa a tela com dado de seis segundos atrás, que é
exatamente o que a tela já mostrava enquanto congelava; o que muda é que a
janela continua andando.

A FOLGA CONTINUA CONTANDO RESPOSTAS, E NÃO TIQUES, e é por isso que existe a
`self._geracao`: sem a geração, uma leitura que falhasse seria entregue a dez
tiques por segundo, e os `MUDOS_SEGUIDOS_QUE_VOLTARAM` da
`FolgaDoServicoMudo` — três respostas mudas — queimariam em 300 ms. O
tique só mexe na folga quando a geração ANDA; entre duas respostas ele
repinta o que já tinha.

A CADÊNCIA É A DA ABA (`definir_intervalo`, 01/12/2026): o tique na aba que pinta o
aparelho vivo, o tique lento nas outras; nunca mais depressa que o tique. Parada, não lê.
~~~~

## test_a_janela_le_o_estado_na_cadencia_da_aba

`tests/unit/test_a_janela_le_o_estado_na_cadencia_da_aba.py` e `interface/hefesto_vivo.py`
(`ABAS_COM_O_APARELHO_VIVO`, `LeitorDoEstado.definir_intervalo`, `Piloto._a_carga_e_devida`).
A-JANELA-LE-O-ESTADO-NA-CADENCIA-DA-ABA-01.

~~~~text
MEDIDO EM 01/12/2026 (piloto oculto num lar de mentira, 60 s por aba, mesa
p1-usb,p2-bt,p3-usb,p4-bt, `mesa_viva.estado_do_daemon` contado e CPU do processo da janela pelo
getrusage, com a abertura dentro): toda aba lia o serviço a ~580 vezes por minuto e montava o
pacote a cada tique. A cadência agora segue a aba: a que pinta o aparelho vivo (a Jogar com os
controles, Gatilhos, Conexões, a Calibrar, o Mapa do controle, a janela do Modo Imersão), e
qualquer aba com a Navegação Interna ligada e a janela na frente, lê e monta a cada tique; as
outras leem no tique lento (`TIQUES_DO_TIQUE_LENTO`, 1 s) e preparam o contexto e o pacote só
com estado novo, com a pintura esquecida (gesto, troca de aba) ou no tique lento; o gesto que
volta pede leitura já (`ler_ja`). Antes/depois, CPU em 60 s: 04 5,07/3,19 s; 05 4,61/3,24;
06 5,00/3,29; 07 4,24/3,70; 09 7,97/4,39; 10 5,40/3,37; as vivas sem mudança (01 8,10/8,63,
03 5,73/5,54, 08 6,31/6,03); leituras por minuto nas outras, ~580 para ~69; tique mediano dessas,
~1 ms para 0,1 a 0,5 ms. Total das nove abas: 52,4 s para 41,4 s. A janela escondida segue
lendo de segundo em segundo, como antes: a régua do controle que sai escondido depende disso.
NOTA DATADA (06/12/2026, O-ESTADO-QUE-A-ABA-PEDE-01, parte D): o tique anda pelo evento (cada
geração nova do leitor, a carga pronta, o gesto que voltou e a pintura que voltou com tique
pulado); o relógio do tique passa de `TIQUE_MS` a `TIQUE_MS * TIQUES_DO_TIQUE_LENTO` (1 s) e é só a
rede, menos para os instrumentos que contam tiques (`ms_do_relogio_do_tique`). A aba viva lê a cada
tique nominal e monta a cada estado novo; a régua mede as leituras por tique nominal, com a 03 de
analógicos andando. Com o estado imóvel, a fase à vista das réguas da janela aberta conta passos
do roteiro, e não tiques.
~~~~

## test_o_prazo_vencido_nao_diz_desligado

`tests/unit/test_o_prazo_vencido_nao_diz_desligado.py` e `app/ipc_bridge.py`
(`desfecho_da_ultima_chamada`, `erro_sem_resposta`). A-TELA-DIZ-DEMOROU-E-NAO-DESLIGADO-01.

~~~~text
MEDIDO EM 01/12/2026: `_corpo_do_daemon` e `_safe_call` devolvem `None`/`False` tanto para o
serviço parado quanto para o que não respondeu no prazo, e a 05 (nove lugares), a 08 (um) e a 04
(a cor) traduziam os dois em «o Hefesto não está rodando — ligue na aba Sistema» ou «pode estar
desligado». No diário do serviço, 01/12 03:39:31, a vibração gravou em 744 ms e a janela disse
«não está rodando» no mesmo segundo; às 03:40:40 o serviço foi reiniciado. A cura: o `_run_call`
guarda, por fio, o desfecho da última chamada (`atendeu`, `parado`, `recusou`, `mudo`, pelo mesmo
`_estado_do_erro` do `pedir_ao_servico`), e o `erro_sem_resposta` dá, no mudo, o
`ServicoDemorouError` («o Hefesto demorou a responder; o pedido segue») e, no resto, o erro com a
frase de parado de quem chama. Mudou só o texto: nenhum botão, nenhuma cor, e a gravação do
cartão da Vibração é a mesma. A régua chama os gestos contra um serviço de mentira que aceita e
não responde (todos dizem a demora) e sem serviço (todos dizem desligado).
NOTA DATADA (01/12/2026, depois do desenho): a frase do mudo não vai à tela, só ao diário
(`[gesto demorou]`), e o botão também não pisca a recusa: o pedido segue, e a tela está em
limpeza, sem recado do serviço. A recusa dos outros casos segue como era (o botão pisca, a frase
vai ao diário). A régua é `tests/unit/test_o_servico_que_demorou_nao_pisca_nem_fala.py`.
~~~~

## test_o_lar_de_sessao_reserva_o_xdg_que_aponta_dentro_do_home

`tests/unit/test_o_lar_de_sessao_reserva_o_xdg_que_aponta_dentro_do_home.py` e `tests/conftest.py`
(`_folhas_do_produto`, `_espelhar_o_lar`). LAR-DE-SESSAO-XDG-01.

~~~~text
MEDIDO EM 01/12/2026 (fecho 10, FECHO_SUITE_FAIXAS=3): a faixa leve do `rodar-a-suite.sh` roda
cada parte com `HOME=$lar` e `XDG_CONFIG_HOME=$lar/config`, `XDG_STATE_HOME=$lar/state`, sem o
ponto. O espelho do lar de sessão só reservava as quatro pastas de nome padrão
(`.config/hefesto-dualsense4unix`…), e `config`, `state` entravam por link para as da faixa: o
`XDG_CONFIG_HOME` da sessão virava `<lar de sessão>/config`, que o disco resolve para
`$lar/config`, e a guarda do real (que protege o `XDG_*` de quem roda) recusava toda escrita
feita fora de um caso: fixture de módulo, coleta, teardown depois do `monkeypatch`. Foram 137
ERROR em seis arquivos de tela e o portão CANARIO-FS-01 vermelho em nove partes. Fora da faixa
o defeito não aparecia porque o `XDG_*` de quem roda tem o nome padrão. A cura: o espelho
reserva, além das quatro, cada pasta do produto sob o caminho que um `XDG_*` aponta dentro do
HOME, e o link entra só no que não é do produto.
~~~~

## test_o_gatilho_aplicado_vai_para_o_perfil

`tests/unit/test_o_gatilho_aplicado_vai_para_o_perfil.py` e `interface/pacotes/a03_gatilhos.py`
(`_aplicar`, `_guardar_no_perfil`). A docstring do módulo, como estava até 01/12/2026, quando o
lugar da gravação passou a ser o que a coluna mostra (D-0112-O-GATILHO-GRAVA-ONDE-A-ABA-MOSTRA).

~~~~text
A RÉGUA DA D2 NOS GATILHOS: o que se aplicou no clique VAI PARA O DISCO.

O pedido de 05/09/2026: cada ajuste de cada aba fica no perfil, para cada
controle, e o perfil salvo o devolve no jogo e nos dias seguintes.

A decisão que o atende é a **D2** —
o registro «AS-TRES-DECISOES-DO-PERFIL-medidas-e-decididas» de 05/09/2026:
*"persistência no clique em toda parte, com o rodapé como rede de segurança"*.

O DEFEITO, MEDIDO ANTES DA CURA
--------------------------------
`controllers[uniq].triggers` não persistia por clique nenhum. O `_RASCUNHO`
desta aba guardava o gatilho aplicado NESTA SESSÃO e o rodapé não o alcançava —
`pacotes/rodape.py` não importa `a03_gatilhos`. Clicar `Rígido` no L2 e depois
"Salvar Perfil" gravava o gatilho DE ONTEM, porque o rodapé monta o rascunho a
partir do PERFIL NO DISCO. A própria aba já dizia isso pela outra ponta, na
docstring do `reenviar`: *"o Aplicar do rodapé não é substituto — ele manda o
rascunho montado a partir do PERFIL NO DISCO"*.

AS SETE COISAS QUE ESTA RÉGUA COBRA
------------------------------------
1. **O clique grava onde a coluna mostra.** Sem peça daquele controle, a coluna
   mostra o perfil, e `modo` e `imersao` põem o gatilho na seção global do perfil
   ativo; a peça por controle não nasce do clique
   (D-0112-O-GATILHO-GRAVA-ONDE-A-ABA-MOSTRA). Com a peça, muda a peça.
2. **SÓ O LADO TOCADO.** Clicar no L2 não pode escrever opinião sobre o
   R2: `profiles/manager._controllers_to_specs` lê `model_fields_set` lado a
   lado, e um `Off` implícito virado explícito SILENCIA o gatilho direito.
3. **O `reenviar` NÃO grava.** Ele reenvia o que está na tela, e a tela pode
   estar mostrando o global — persistir criaria uma opinião por-controle que
   quem usa nunca deu.
4. **Nada mudou, nada grava.** Regravar o perfil idêntico troca a data do
   arquivo e faz o daemon reaplicá-lo.
5. **O aparelho recusou, o disco não guarda.** A guarda é a mesma do rascunho.
6. **Sem perfil ativo não grava e NÃO levanta** — o efeito foi para o aparelho e
   o rascunho o segura; dizer "não deu" sobre um efeito que se sente na mão
   seria a tela mentindo do lado caro.
7. **QUANDO MEIO ATO DEU CERTO, A FRASE DIZ AS DUAS METADES** — 06/09/2026, a
   decisão **D-17** (*"as duas abas falam"*),
   a sprint `AS-DUAS-ABAS-FALAM-01`. Perfil NOMEADO
   que não abre não cala mais: o recibo sai *«… aplicado · o efeito FOI para o
   aparelho, mas não consegui ABRIR o perfil …»*, pelo canal do `recado` verde
   e nunca pelo `RuntimeError` laranja — um gesto que fez o que prometeu no
   aparelho não é recusa.

A MORDIDA: apague o `_guardar_no_perfil(...)` de `_aplicar` (ou troque o
`guardar` para `False`) — o caso 1 reprova dizendo que o clique não chegou ao
disco. Densifique os dois lados em `_com_os_gatilhos` (o que o código fazia até
05/09) — o caso 2 reprova dizendo que o R2 ganhou dono sem ninguém pedir. Devolva o
`except Exception: return` de `_guardar_no_perfil` (o que o código fazia até
06/09) — o caso 7 reprova nos QUATRO lugares em que ele fala.
~~~~

## ritmo_do_fio

`src/hefesto_dualsense4unix/core/ritmo_do_fio.py (docstring do módulo)`. Os três intervalos que o fio do controle repete em módulos diferentes (01/12/2026).

~~~~text
Os valores são os que já valiam em cada módulo; este arquivo só lhes deu o dono.

* Vibração do jogo, 1/60 s (`TETO_DA_VIBRACAO_S`): no máximo 60 pares de motor por segundo por controle, a mesma
  conta do laço de leitura (`DEFAULT_POLL_HZ = 60`, `daemon/lifecycle.py`). O que o teto atrasa fica pendente e
  sai no tique seguinte, e o último valor, sobretudo o zero, sempre chega (`daemon/subsystems/vibracao_do_jogo.py`).
* Gatilho e háptica do jogo, 1/50 s (`TETO_DO_GATILHO_E_DA_HAPTICA_S`): no máximo 50 eventos por segundo por lado.
  É a janela de 20 ms do envelope da háptica (`JANELA_S` e `PASSO`, 0,02 s em `integrations/envelope_da_haptica.py`),
  e o gatilho (`daemon/subsystems/gatilho_do_jogo.py`) usa o mesmo teto. A árvore não registra por que o rumble é 60
  e estes dois são 50: o dono guarda os dois como estão, e quem quiser unificar mede antes.
* Piso de uma volta, 4 ms (`PISO_DA_VOLTA_S`): o intervalo de serviço do endpoint de saída do DualSense no cabo
  (`bInterval 6` em USB High Speed, 2^5 x 125 us = 4,00 ms; `docs/protocol/driver-hid-playstation.md`, «Cabo: 250
  Hz»), que é também o espaço entre dois relatórios de entrada no cabo (`HZ_DO_CABO = 250`). Escrever mais depressa
  só enfileira pedido no controlador USB compartilhado (`PISO_DE_ESCRITA_DO_CABO_SEC`, A-VIBRACAO-DO-JOGO-NAO-ESPERA-
  O-SONO-DA-VOLTA-01); publicar um estado do mesmo controle em menos de 4 ms não diz nada novo
  (`INTERVALO_MINIMO_DA_VOLTA_S` do fio de entrada e `INTERVALO_MINIMO_S` do servidor DSU).
~~~~

## a_ponte_em_fatias_no_ar

`scripts/ensaios/a_ponte_em_fatias_no_ar.py (docstring do módulo)`. O ensaio que conta a ponte em fatias no ar, com a cura do sinal automático e da janela de saída parada (02/12/2026).

~~~~text
a_ponte_em_fatias_no_ar.py — quanto a ponte tira do ar de um adaptador, medido por deslocamento.

A-PONTE-SE-CONTA-EM-FATIAS-NO-AR-01 (09/10/2026).

A PERGUNTA
----------
Quantas fatias por segundo uma ponte (o ``0x36`` de 93,75 relatórios/s) tira de um
adaptador? O tipo do pacote no ar (3-DH3 de 3 fatias ou 2-DH5 de 5) não se vê pelo
HCI do host; o que se vê é o que a ponte TIRA da entrada, que é elástica e ocupa
todo o ar que sobra. Então o custo sai do deslocamento::

    D(p) = 2 x (soma dos Hz de movimento com 0 pontes - soma com p pontes)

em fatias por segundo, por adaptador (cada relatório de entrada custa 2 fatias,
``radio_da_mesa.FATIAS_POR_RELATORIO_DE_ENTRADA``). Do custo por ponte, ``D(p)/p``,
saem os dois ``k`` candidatos: o do modelo LÍQUIDO (o do mapa do rádio,
``(k - 1) x 93,75``) e o do BRUTO (``(k + 1) x 93,75``). Quem decide qual vale é o
``k`` que cai num pacote que existe (3 ou 5).

O QUE ELE FAZ, NO APARELHO
--------------------------
Roda com o daemon NO AR: a ponte vive nele. Num adaptador escolhido, com os
controles que estiverem nele, sobe 0, 1 e 2 pontes tocando sinal no nó de som de
cada controle (a ponte sob demanda sobe com som), e em cada passo lê, por janela
(30 s, os 5 primeiros descartados): o Hz de movimento de cada controle (o
``state_full``, que vem do evdev e nunca do ``poll.tick``), a entrada e a saída
do adaptador (um ``MedidorDeAr`` PRÓPRIO, ``HCIGETDEVINFO``), o papel mestre de
cada enlace e as pontes que o daemon diz de pé. Antes do primeiro passo ele acha
o sinal mais baixo que mantém a ponte de pé, para a carga não ser sensação. O «auto» nunca tenta
o silêncio digital (a bomba não escreve o silêncio: a ponte fica de pé e nada vai ao ar; a medida
de 01/12/2026 saiu assim, com a saída parada em ~45 ACL/s nas três janelas). E a janela com ponte
cuja saída não sobe ao menos ``SAIDA_MINIMA_POR_PONTE`` por ponte (metade dos 93,75 relatórios/s)
sobre a janela sem ponte é inválida, com o motivo escrito.

Não escreve nada no controle nem no ``~/.config``. Nenhum endereço sai: o
adaptador é «1», «2» pela ordem do endereço, o controle é «controle 1..4», e o
nome do nó de som nunca é impresso.

CONTROLE NEGATIVO
-----------------
O ``medir`` fecha a sessão com mais uma janela de 0 pontes. Duas janelas sem ponte têm de dar o mesmo
Hz: a diferença, em fatias por segundo, é o ruído da medida, e ``conferir`` reprova a tabela gravada
cujo ruído passa de ``RUIDO_MAXIMO_DO_ZERO`` (um quarto do custo da menor ponte possível) ou que não
tem as duas janelas. ``--sem-controle-negativo`` a tira.

A ESCADA ALÉM DO TETO
---------------------
``--alem-do-teto`` deixa pedir mais pontes que ``radio_da_mesa.PONTES_POR_ADAPTADOR_MEDIDO``: sobe uma por vez e para
na primeira queda, anotando em ``ate_cair_s`` o segundo em que a ponte caiu (``None`` se não caiu).
Queda aqui é resultado, e nenhum jogo roda junto; o daemon segue com o governador ligado.

RECUSA
------
Sem ``--medir`` (só descreve o plano); com mais pontes que
``radio_da_mesa.PONTES_POR_ADAPTADOR_MEDIDO`` (em 22/09/2026 a terceira derrubou os quatro
controles; em 02/12/2026 as quatro ficaram de pé), a menos que ``--alem-do-teto``; com o daemon fora do ar; com jogo aberto; com mais pontes que
controles no adaptador.

USO
---
    a_ponte_em_fatias_no_ar.py medir --adaptador 1 --rotulo "porta direta" --saida x.jsonl --medir
    a_ponte_em_fatias_no_ar.py resumo x.jsonl [--md]
    a_ponte_em_fatias_no_ar.py gravar x.jsonl     # a tabela vira tests/fixtures/.../medido.json
    a_ponte_em_fatias_no_ar.py conferir           # a constante, o CSV e o desenho seguem a tabela

Gravada a tabela, o ``FATIAS_DA_PONTE``, a procedência da linha do ``k`` no
``docs/data/orcamento-de-ar.csv`` e o ``MARGINAL_DA_PONTE`` do mapa do rádio têm de
dizer o ``k`` que a tabela mede, e a régua cobra.

OS INTERRUPTORES (trocar X por Y no ensaio sem editar código)
-------------------------------------------------------------
``--sem-controle-negativo``, ``--alem-do-teto``, ``--janela`` / ``HEFESTO_PONTE_JANELA_S`` (30), ``--descarte`` /
``HEFESTO_PONTE_DESCARTE_S`` (5), ``--pontes`` / ``HEFESTO_PONTE_PONTES`` («0,1,2»),
``--sinal`` / ``HEFESTO_PONTE_SINAL_DBFS`` («auto», ou um nível como «-60»), e no
resumo ``--k`` / ``HEFESTO_PONTE_K`` (o ``k`` que a previsão usa; o padrão é o
``FATIAS_DA_PONTE`` do produto) e ``--controles`` / ``HEFESTO_PONTE_CONTROLES`` (4: com
quantos controles no adaptador a última linha conta as pontes que cabem).

As réguas: ``tests/unit/test_a_ponte_se_conta_em_fatias_no_ar.py``.
~~~~

## test_a_secao_cabe_o_painel_aberto

`tests/unit/test_a_secao_cabe_o_painel_aberto.py (docstring do módulo)`. A régua da seção do Rádio com o painel aberto, com a medida de 06/10/2026, a de 29/10/2026 e a do desenho dos adaptadores de 02/12/2026.

~~~~text
A seção Rádio cabe o painel aberto — desenho de Conexões de 06/10/2026, item 2.

O painel do «Conectar» é absoluto e seguia a altura da seção: com as entradas fechadas a seção tinha
169 px, o painel pedia 488 com oito aparelhos perto, e a lista rolava por dentro com o miolo vazio
embaixo (fotos 3 e 4 do relato). A régua abre o mockup no WebKit, na janela do piloto (1212 x 809),
com as entradas fechadas e oito, três e vinte aparelhos perto, e mede o painel e a seção.

MORDIDA: a MESMA página com a conta da seção desligada (`return` no topo de
`aSecaoCabeOPainel`) volta a cortar a lista.

Em 29/10/2026, a pedido, o título «Outros dispositivos sem fio» saiu, e com ele o selo do Wi-Fi
em 5 GHz que subia para o título quando a seção não cabia. A régua mede, com as linhas da cena do
desenho, que a linha do Wi-Fi fica à vista e o miolo não rola a 1212 por 809, 1212 por 790 e 1512
por 860, sem título nenhum. MORDIDA: o título de volta antes dos outros rádios faz o miolo rolar a
1212 por 790.

Em 02/12/2026 o desenho aprovado dos adaptadores (2A) abre todas as caixas, uma embaixo da outra: a
seção já nasce mais alta que o painel e rola no miolo. A conta da seção segue valendo com as caixas
fechadas, que é onde a régua a mede; com as caixas abertas, a lista do painel aparece inteira sem a
página rolar. A linha do Wi-Fi fica alcançável no miolo, sem título, e o título de volta só
aumenta o que o miolo rola.
~~~~

## test_a_janela_estica_com_teto

`tests/unit/test_a_janela_estica_com_teto.py (docstring do módulo)`. A régua da largura como era até 02/12/2026, quando a janela larga tirou a moldura e o teto de 1600 px: a decisão de 08/09/2026 de esticar com teto, a medida que a sustentava e a mordida de então.

~~~~text
A RÉGUA DA LARGURA: o desenho acompanha a janela, até um teto.

DECISÃO, 08/09/2026, com o produto instalado e os quatro DualSense na mesa.
O relato foi o sintoma: o fundo fica completamente preto.

MEDIDO, NÃO ERA FALTA DE FUNDO. O `body` do `topo.html` já pinta `#11121a`; o
que se via era a cor da casa, só que MUITA — a `.janela` parava em 1180px
enquanto a janela maximizada tem ~1900, deixando ~360px de casa de cada lado. A
recomendação foi levada ao usuário e o usuário aprovou.

O QUE ESTA RÉGUA GUARDA, e o que deliberadamente NÃO guarda
----------------------------------------------------------------
A régua guarda a DECISÃO: **estica, com teto**. As três metades disso são
mensuráveis e estão aqui — cresce com a janela, para num teto, e continua
encolhendo até o piso.

A régua NÃO crava o 1600 como dogma. O número é hipótese com razão escrita, e a
razão está no `topo.html`: as dez páginas foram medidas em 1180, 1400, 1600 e
1900, nada quebrou em nenhuma, a coluna por jogador da Gatilhos ganhou **46%**
(228 -> 333px) e o preço de leitura dobrou em vez de triplicar. Quem remedir e
achar melhor troca o número **e** a razão; o que esta régua reprova é o dia em
que a largura voltar a ser FIXA, ou crescer sem limite.

O PISO NÃO MUDOU, e é a parte que se lê errado
-----------------------------------------------
`interface/janela.LARGURA_DO_DESENHO` continua 1212 (`16+1180+16`), e continua
certo: 1180 é o ponto abaixo do qual as colunas em px do miolo não têm para onde
encolher. O que mudou é que **o CSS não escreve mais esse número** — quem segura
o piso agora é o zoom da janela (`folha_da_casa.tamanho_que_cabe`): a janela que
encolhe abaixo do desenho ganha zoom menor que 100 %, e a vista em CSS continua
com 1212 de largura. Esta régua mede isso de propósito, para que apagar aquela
conta deixe de ser barato.

A MORDIDA
---------
Troque `width:min(100%,1600px)` por `width:1180px` no `interface/topo.html`,
regere e publique. Cai o primeiro caso, com o desenho parado em 1180 numa janela
de 1600 — que é a sobra fotografada. Troque por `width:100%` e cai o
segundo, o do teto.
~~~~

## test_o_cadeado_da_moldura_nunca_sai_da_janela

`tests/unit/test_o_cadeado_da_moldura_nunca_sai_da_janela.py (docstring do módulo)`. A régua do cadeado como era com a barra dos controles no topo, até 02/12/2026: a medida de 26/10/2026 com os quatro plásticos de nome longo e as mordidas de então.

~~~~text
O cadeado da moldura nunca sai da janela (26/10/2026).

O-BOTAO-QUE-TRAVA-A-NAVEGACAO-DOS-CONTROLES-01. Medido na conferência, no piloto em lar de
mentira: com quatro controles na fita e o piso de 1212 px, o botão com rótulo («Travar
navegação») passava da janela; só com o cadeado, os quatro plásticos de nome mais longo
(«Galactic Purple», «Starlight Blue») ainda o empurravam 39 px para fora. A cura mora no
``topo.html``: o perfil ativo cede primeiro (``flex-shrink`` mil vezes maior), e depois o nome
do plástico nos chips, com reticências.

MORDIDAS (26/10/2026, executadas aqui): tirar o ``.fita{min-width:0}`` da 03 (a 01 não tem
fita desde D-2810-AS-ABAS-DOS-CONTROLES-NA-JOGAR) reprova
``test_com_quatro_plasticos_longos_o_cadeado_fica_na_janela``; tirar o ``flex-shrink:1000`` do
perfil ativo reprova ``test_o_nome_longo_do_perfil_corta_o_dele_e_nao_o_dos_controles``.

A letra ``larga`` (27/10/2026, O-CABECALHO-TEM-FOLGA-PARA-A-LETRA-DE-QUALQUER-COMPUTADOR-01)
põe meio pixel a mais por letra. MORDIDA: no rootfs do ubuntu-26.04, o ``topo.html`` de
``1c8a5a93a`` reprova o perfil longo na letra larga com os quatro chips cortados, e o de agora
passa.
~~~~

## test_a_04_o_anel_do_dono_veste_o_aparelho

`tests/unit/test_a_04_o_anel_do_dono_veste_o_aparelho.py (docstring do módulo)`. A régua do anel e dos itens do antes e depois da troca, até 04/12/2026, quando a seção da troca saiu da 04 com a legenda do desenho (A-ILUMINACAO-PUBLICADA-SAI-SEM-SOBRA-DO-DESENHO-01).

~~~~text
A COR DO PLÁSTICO DA 04 NÃO SE CRAVA — nem no anel, nem no antes/depois.

A LEI de produto (03/09/2026): cada pessoa tem um DualSense diferente; o mapa das
cores, dos glifos, dos controles e dos ids existe para o projeto usar, nada se crava,
e quem liga o seu controle vê o app adaptado a ele.

O DESENHO GRANDE já vestia o aparelho desde 03/09 de manhã — o `data-colorway`
com o alvo `atributo`, e a folha das cores com os vinte e oito modelos do mapa
do produto. O que sobrava na `04-iluminacao` eram **doze `--plastico:#hex`** em dois
lugares, e os dois pareciam curados sem estar:

    4  o anelzinho do dono, dentro de cada botão da fileira de números
    8  os itens do "Trocar o número: o antes e o depois", no rodapé

OS DOIS TINHAM ENDEREÇO E NENHUM TINHA ALVO, e isso é **meia fechadura**. O
`achar()` do piloto encontra pelo endereço; o `data-hef-alvo` é o que diz o que
escrever quando ele chega lá — e sem ele o `escrever()` cai no ramo padrão e
faria `el.textContent = "#e35b8c"` dentro do anel. Os dois contavam com o pai:
a fileira é reescrita inteira pelo alvo `html`, e a seção da troca pelo
`blocos:`. Nenhuma das duas coisas se lê no HTML — a primeira é do pai, e a
segunda mora no JavaScript —, então para as duas réguas desta casa aquilo era
cor congelada, e era acusado com razão pela letra da régua: um pai endereçado não
dá ao filho o direito de trazer cor congelada.

A CURA É O PAR COMPLETO: endereço próprio (`players.dono.N`, um por número, e
`troca.item`) mais `data-hef-alvo="plastico"`, e o pacote emitindo o valor. O
que a página ganha: o anel e o item passam a deixar o **selo da visita**, que é o
único fato que a tela não mostra — que o piloto esteve ali com um valor.

MEDIDO NO WEBKIT DESTA MÁQUINA, com uma mesa forçada a **Nova Pink** e **Astro
Bot** — dois modelos que o desenho da 04 não tem::

    players.dono.1  --plastico #e35b8c   borda computada rgb(227, 91, 140)
    players.dono.2  --plastico #e8e4dc   borda computada rgb(232, 228, 220)
    troca.item x4   selo `data-hef-visto="1"` nos quatro

NADA AQUI É DIGITADO. Os hexes esperados saem de `monta.cor_da_zona`, que lê a
folha que `scripts/gerar_cores_do_dualsense.py` escreve do
`docs/data/cores-do-dualsense.csv`; os alvos que o pintor sabe escrever saem do
próprio `hefesto_vivo.py`; e o veredito sobre a página é o do PORTÃO, carregado
do arquivo — uma segunda régua colada aqui divergiria dele no primeiro ajuste.
~~~~

## apply_game_rumble

`src/hefesto_dualsense4unix/daemon/subsystems/gamepad.py` (docstring de `apply_game_rumble`). A docstring como era até 04/12/2026, com a história de cada regra; o contrato ficou na função.

~~~~text
Aplica no controle FÍSICO o rumble vindo do jogo (FF do vpad).

Devolve o par (weak, strong) EFETIVO que foi escrito no controle, ou
``None`` quando nada foi escrito (rumble fixado pela GUI vencendo, ou
escrita recusada pelo backend). MOTOR-QUE-NAO-SE-VE-01, 09/08/2026: o
valor de retorno é o único jeito de o vpad — e por ele a aba Status —
saber o que chegou aos motores. Entre o pedido do jogo e este par há a
multiplicação da política de intensidade, e era invisível: em
`economia` (0,3) um pedido de 1 vira ZERO e a tela continuava dizendo
"vibração chegando". Chamador que ignora o retorno continua correto (era
o contrato até aqui).

FEAT-VPAD-FF-PASSTHROUGH-01. Decisões (documentadas):
  - O par FIXADO manual VENCE, no controle dele: com rumble fixado
    (quem usa testando os motores pela GUI), o FF do jogo para AQUELE
    controle é IGNORADO — o reassert de 200ms manteria o valor fixado de
    qualquer forma; ignorar evita briga de escrita HID. Os outros
    controles seguem com o jogo (`rumble.par_fixado_vale_para`,
    03/10/2026). Em passthrough (`rumble_active is None`) o reassert é
    no-op e o FF do jogo manda sozinho.
  - A política global de intensidade é aplicada AQUI (mesmo multiplicador
    do reassert) — o slider vale também para o rumble do jogo.
  - VIBRACAO-POR-MOTOR-01 (04/09/2026): e o degrau não vai sozinho — cada
    motor leva a SUA barra, `efetivo(motor) = degrau x barra(motor)`. Os
    dois `mult` abaixo saem de :func:`_mults_por_motor`, e por isso `weak`
    e `strong` podem sair com fatores diferentes do MESMO controle: é o
    caso do ensaio, `degrau 150 · fraca 100 · forte 50 → 150 % e 75 %`. Sem
    barra escrita no perfil os dois fatores são o degrau, e o par é
    byte-idêntico ao que era.
  - `target_uniq` (MAC) mira o controle de UM jogador via a API por-uniq
    do backend (`set_rumble_for`, PERFIL-01) — SEM o flip transitório do
    seletor global (`set_output_target`) que existia antes: o flip corria
    com o executor multi-thread (max_workers=2) e, com o estado desejado
    keyed pelo alvo lido na hora, uma escrita da GUI intercalada
    persistiria config no controle errado. O seletor de quem usa nunca é
    tocado.
  - BROADCAST-PROIBIDO-01 (24/08/2026): a decisão passou a ser a MESMA dos
    três irmãos deste arquivo (`apply_game_trigger`, `apply_game_lightbar`,
    `apply_game_player_leds`) — `target_uniq` **pedido** (não-`None`) e não
    casado (ou backend sem a API por-uniq) **descarta com log, nunca
    broadcast**: replicar o pulso do jogador 2 nos outros três é o próprio
    defeito que esta invariante existe para proibir. A ressalva que
    continua valendo: `target_uniq is None` **não** é o mesmo caso — um
    backend sem `primary_uniq` (ex.: `FakeController`) ou uma mesa de um
    controle só nunca pediu endereço, e ali broadcast e mira são a mesma
    coisa. A recusa vale só quando um endereço FOI pedido e não casou.
  - NO-MODO-XBOX-TUDO-FUNCIONA-01, parte 4 (29/09/2026): com ``vpad`` o
    pad ``uinput`` (o que só tem os dois motores para o jogo), o par
    efetivo vai também à háptica fina do lugar (:func:`_levar_a_haptica_fina`).
    Quando a háptica fina o leva até o controle, os motores do HID ficam em ZERO —
    o bit que pede rumble ao firmware cala a háptica por áudio — e o par
    devolvido é o que chegou pela háptica. Sem ``vpad`` (os chamadores de
    antes) nada muda.
  - A-FORCA-DA-VIBRACAO-DE-CADA-CONTROLE-SAI-DE-UM-FUNIL-SO-COM-A-BATERIA-
    DELE-E-O-TETO-01 (09/10/2026): a força é a do controle que recebe
    (:func:`_mults_por_motor`). Sem ``target_uniq`` e sem ``vpad``, numa
    mesa que se escreve por controle, o pedido vai a cada um que o
    ``set_rumble`` alcançaria, com a força dele.
  - A vibração de cada controle vira evento (13/10/2026): cada
    pedido, inclusive o que o par fixado vence, vira o evento ``jogo.vibracao`` com
    o par pedido e o efetivo (`vibracao_do_jogo`); a batida de 250 ms sai do tique.
~~~~

## o `set_button_actions` do mouse virtual (`integrations/uinput_mouse.py`)

A docstring antiga, movida para cá em 04/12/2026 (a do código ficou com o contrato):

    Troca o que os botões fazem NESTE device. `None` volta ao de fábrica.

    FEAT-ACOES-DE-BOTAO-01 (01/09/2026). `do_mouse` é a primeira sacola do
    `core/acoes_de_botao.resolver()` — botão -> `BTN_*` —, e é o perfil que
    a decide. Sem chamada, o device segue com os três mapas de fábrica, que
    é o comportamento de sempre.

    OS TRÊS MAPAS SÃO RECONSTRUÍDOS DO ZERO a cada chamada, e não remendados:
    um `update()` deixaria vivo o botão que a escolha ANTERIOR tinha posto e
    a nova tirou — o perfil trocaria de dono e o botão continuaria clicando.

    UM BOTÃO ESTÁ EM UM MAPA SÓ. `BTN_*` é do mouse; `KEY_*` do d-pad e do
    tap continuam vindo do padrão, porque quem os troca é o teclado virtual
    (a segunda sacola do `resolver`), e não este device. Pôr a mesma tecla
    nos dois faria o botão emitir duas vezes.

    `calados` É A SEGUNDA SACOLA QUE FALTAVA — 06/09/2026, ONDA3-MOTOR-01, e
    a sacola nasce de um defeito medido: `do_mouse` **não distingue "não é do
    mouse" de "foi calado"**. Um botão posto em `— Nada —` não entra
    em `do_mouse` (o `resolver()` o pula de propósito), logo a subtração
    acima não o alcançava e ele **voltava ao valor de fábrica**. Escapavam
    SEIS dos vinte e dois — as quatro direções do d-pad, o Círculo e o
    Quadrado —, e os outros dezesseis calavam porque os mapas que os
    atendem são SUBSTITUÍDOS inteiros.

    O usuário escolhia `— Nada —`, a tela confirmava, e o botão continuava fazendo
    o que fazia: perda silenciosa de escolha do usuário. Quem monta a sacola é
    `core/acoes_de_botao.botoes_calados()`; `None` aqui quer dizer "ninguém
    informou", e é o contrato de antes byte a byte.

## test_o_lar_de_mentira_nao_acorda_o_portal

`tests/unit/test_o_lar_de_mentira_nao_acorda_o_portal.py (docstring do módulo)`. O lar de mentira não acorda o portal nem o gvfs; em 04/12/2026 os serviços calados ganharam um dono só (O-LOTE-SOB-DBUS-PROPRIO-NAO-ACORDA-O-GVFS-NEM-DEIXA-A-PASTA-01).

~~~~text
OS-PORTOES-NAO-ACORDAM-O-PORTAL-DO-COSMIC-01 (22/10/2026): o lar de mentira não tem portal.

Medido no `--rapido` de 22/10: o Chrome dos três portões de tela pedia o
`org.freedesktop.portal.Desktop` ao D-Bus do `dbus-run-session`, que acordava o portal da
máquina. Com o `XDG_CURRENT_DESKTOP=COSMIC` herdado, o backend do COSMIC morria oito vezes
por portão (`NoCompositor` no journal), e o portal montava o `runtime/doc` e o `runtime/gvfs`
do lar. A cura: o portal é um `/bin/false` no `$XDG_DATA_HOME/dbus-1/services` do lar, e o lar
não herda a sessão gráfica da casa.

AS-PARTES-QUE-TOCAM-A-MAQUINA-NAO-ACORDAM-O-PORTAL-01 (23/10/2026): o D-Bus do fecho da suíte
acordava o portal em 17 das 24 partes (8 pânicos por parte). O `servicos_sem_portal` do
`rodar-a-suite.sh` é o dono dos `.service` do lar das partes leves e do `SUITE_SOB_DBUS_PROPRIO=1`.

MORDIDA: arrancar uma das variáveis do `_AMBIENTE_DE_MENTIRA`, ou a chamada do
`_lar_sem_portal`, ou o `servicos_sem_portal "$_bus"`, e a régua reprova.
~~~~
## test_o_gesto_novo_do_ps

A docstring até 05/12/2026, quando o exemplo do gesto novo passou do Triângulo ao Quadrado (o PS +
Triângulo virou de fábrica pela D-0512-A-TRAVA-SE-DESFAZ-PELO-GESTO-DO-PS):

    O GESTO NOVO DO PS DISPARA, E O REMOVIDO SAI DE VEZ (AS-TELAS-QUE-O-USUARIO-PEDIU-EM-16-10-01,
    N8).

    O pedido de 16/10: os gestos do PS ganham um botão para adicionar gesto novo e outro para
    remover; a seção vigia o atalho proibido, não deixa repetir o que já está em uso e remove
    o gesto que é só o PS sozinho.

    O que se mede aqui, com o daemon de mentira e o `machine.declare` de verdade (o handler do IPC
    grava o `maquina.json` do lar de mentira da suíte):

    1. o «+ Gesto» com o Quadrado faz o PS + Quadrado disparar o que a tabela diz, nos dois
       controles da régua (Starlight Blue no cabo, Galactic Purple no rádio), e o Quadrado do gesto
       não chega ao jogo (o PS + Triângulo é de fábrica desde a
       D-0512-A-TRAVA-SE-DESFAZ-PELO-GESTO-DO-PS);
    2. sem a declaração, o PS + Quadrado é do jogo: nada dispara e nada se cala;
    3. o botão de tirar um gesto de fábrica tira o combo do detector: não dispara e não cala o botão;
    4. a tela recusa o botão já usado, o proibido e o PS sozinho, e o validador do `maquina.json`
       também;
    5. os proibidos são os seis dos gestos dos acessórios, lidos do dono.

    MORDIDAS (feitas à mão, 16/10/2026): tirar a chamada a `_com_a_tabela_da_maquina` de
    `HotkeyManager._combos_configurados` reprova 1 e 3; tirar o `botao_livre` de `novo_gesto` reprova
    4; trocar `BOTOES_PROIBIDOS` por outra lista reprova 5.

## test_todo_clicavel_tem_caixa_na_navegacao_interna

A docstring de antes de 05/12/2026, inteira; desde a D-0512-A-SALA-DO-RADIO-MUDA-PELO-PAINEL-E-PELA-ORDEM o arrasto
das caixas e das linhas da sala do rádio deixou de ficar fora: a linha abre pelo X o painel do Enter e a caixa do
topo é do tipo `ordem`.

A Navegação Interna alcança todo botão de toda página publicada.

A-NAVEGACAO-INTERNA-ALCANCA-TODO-BOTAO-DA-PAGINA-01. O controle anda pela janela por CAIXAS (o que
`__hefNav.ler()` mede) e aciona a selecionada com o X. A régua mede, no Chrome, as páginas
PUBLICADAS (`interface/paginas/`) com o JS de verdade (`hefesto_vivo.NAV_INSTALAR`), em cada estado
em que a página mostra mais botões (parada, cada tela por âncora, cada confirmação que um
`input.abre-conf` abre):

1. todo `<summary>` visível é caixa (o «+ Gesto» da 06);
2. todo `<label for>` de caixa de marcar ou de rádio, com nome, é caixa quando o alvo não é (o alvo
   escondido: «Voltar ao padrão» e «Cancelar» da 06, as sete abas da janela da extensão e os dois
   títulos dobráveis da 07, os títulos das seções da 08);
3. todo item arrastável de uma ordem (`li[draggable]`, o «Qual vale primeiro» da 10) é caixa do
   tipo `ordem`: o X pega, as setas movem, o X solta e entrega o lugar novo como o fim do arrasto,
   e o O (ou o dedo em outra caixa) devolve o item ao lugar de antes
   (D-2811-A-ORDEM-SE-PEGA-E-SE-SOLTA-PELO-CONTROLE). O perfil pego fica inteiro, só com a borda
   grossa da moldura, como no desenho escolhido; cada controle (P1 a P4) segura o seu, e o controle
   que sai da mesa devolve o que segurava;
4. o duplo clique só existe onde a régua declara (o X não dá duplo clique).

FICAM FORA, declarados: o campo de texto arrastável (pede teclado, o mesmo dos campos de texto da
07 e da 10); o rótulo de cursor de ajuda (`cursor:help`: só dica, nunca ação, como os três passos
da calibração, que só mostram a etapa; D-2811-O-ROTULO-DE-AJUDA-NAO-E-BOTAO-DA-NAVEGACAO); o rótulo
de cursor comum (`cursor:default`: a página diz que ali não se clica, como a faixa do cartão aberto
da 01, que só mostra a bateria e o microfone e cujo clique não muda nada;
D-2911-O-ROTULO-QUE-A-PAGINA-DIZ-QUE-NAO-SE-CLICA-NAO-E-CAIXA); e o arrasto das caixas e das linhas
da sala do rádio (08 e mapa do rádio), que outra sprint trata.

MORDIDAS (cada uma tira UMA cura do JS e a régua tem de reprovar): sem `summary,label[for]` no
seletor (o `MAIS`); sem a regra do rótulo de caixa; sem a do cursor de ajuda; sem a do cursor
comum; sem o tipo `ordem`
do `ler()`; sem o clique que entrega o lugar novo no `soltar`; com o esmaecer do arrasto no
`pegar`; com um duplo clique novo numa página. A da seleção em Python arranca o `ORDEM` do
`Selecoes.aplicar`: o X deixa de pegar o item.

## O `_perfil_corrente` da troca automática (`profiles/autoswitch.py`), 06/12/2026

`src/hefesto_dualsense4unix/profiles/autoswitch.py` (`AutoSwitcher._perfil_corrente`). A docstring virou contrato na leva da otimização (fundo-03); o texto de antes, sem corte:

~~~~text
Nome do perfil ATIVO de verdade, sincronizando a crença do autoswitch.

PERFIL-REESCRITO-NA-PARTIDA-01, item 1 (o de maior alcance da leva).
`_current_profile` era escrito num único lugar — o commit do próprio
`_activate` — e NADA o sincronizava com `store.active_profile`. Um
`profile.switch` do usuário (janela, CLI, PS+D-pad) trocava o perfil de
verdade e o autoswitch seguia acreditando no que ELE tinha ativado por
último. A prova está no journal: `profile_autoswitch from_=None
to=jogo_nativo` com outro perfil ativo havia horas — o autoswitch
"entrando" num perfil que já era o ativo, reescrevendo gatilhos, LEDs,
modo e política de rumble por cima do que o usuário tinha escolhido na mão.

A decisão passa a ser tomada contra o estado REAL: `ProfileManager
.activate` publica `store.set_active_profile(...)` em TODA ativação, de
qualquer origem, então o store já era a única fonte honesta — faltava
lê-lo.

Quando a crença diverge, a especificidade (`_current_especifico`, que
arma o lado lento do debounce assimétrico UX-04) vira `True` —
"trate como perfil específico" — porque um nome novo com a
especificidade do perfil ANTIGO seria uma terceira crença errada.
`True` é o palpite seguro e o único gratuito: ele apenas torna mais
CARO sair do perfil rumo a um genérico (12 s em vez de 0,5 s), e depois
de um gesto explícito do usuário ficar tem custo zero, enquanto sair rápido
reabre o flap que a UX-04 fechou. Nada de reler o disco aqui: o
`ProfileManager.get` varre o diretório de perfis, e a docstring do
`_current_especifico` já proíbe I/O nesta decisão. O palpite é
corrigido de graça no próprio tique — ver `_tick`, quando o candidato
selecionado é o perfil corrente.

`active_profile` vazio/ausente/não-string (store parcial, dublê
`MagicMock`) NÃO derruba a crença: sem evidência positiva, vale o
comportamento histórico.

O EFEITO COLATERAL, declarado porque é real: o restore de boot também
publica em `store.active_profile`, então o autoswitch deixa de "entrar"
no perfil que o boot acabou de restaurar (antes, a crença `None` fazia
o primeiro tique re-ativá-lo ~1 s depois). Isso não é perda — é o
`BUG-BOOT-RESTORE-FLIPS-EMULATION-01` sendo respeitado: o restore de
boot monta o manager com `mouse_applier=None` e `mode_applier=None` de
propósito, porque no boot quem governa a emulação são os FLAGS
PERSISTIDOS, não o perfil (com o applier ligado, um `point_and_click`
como last_profile matava o gamepad restaurado e invertia a escolha do usuário
a cada boot). A re-ativação pelo autoswitch reintroduzia por acidente
exatamente o que aquela cura removeu.
~~~~

## O resgate da janela cega (`integrations/window_detect.py`, `WindowReaderDiag.maybe_recover`), 06/12/2026

`src/hefesto_dualsense4unix/integrations/window_detect.py` (`WindowReaderDiag.maybe_recover`). A docstring virou contrato na leva da otimização (fundo-03); o texto de antes, sem corte:

~~~~text
Troca o backend em-place quando o atual está cego e há alternativa.

AUTOSWITCH-HEAL-01 (22/07): no login o daemon pode nascer ANTES de o
compositor exportar WAYLAND_DISPLAY/DISPLAY para o systemd --user —
o backend era fixado em Null UMA vez e o perfil-por-jogo ficava morto
a sessão inteira (medido: `window_detect_diag_seeded backend=null` no
boot com o env presente minutos depois). O poll chama este método
(rate-limitado no chamador) DEPOIS de re-importar o env; quando a
re-detecção sai do Null, o backend é trocado em-place e o autoswitch
volta à vida sem restart. Retorna True quando recuperou.

D-TROCA-DE-PERFIL-CEGA (25/08/2026): o segundo caso é o XWayland
MORTO numa sessão Wayland (ver `_xwayland_morto_com_wayland_vivo`).
Aqui NÃO se chama `detect_window_backend()` — a função devolveria `xlib` de
novo se o env ainda não tiver o `WAYLAND_DISPLAY` que este método
acabou de ver; o resgate monta o composto direto.

**A troca DEIXOU de ser de mão única — 02/09/2026.** A detecção trocava o
`xlib` pela cascata Wayland e pronto: quem casava perfil por
`process_name` perdia o casamento até o próximo start do daemon, mesmo
que o XWayland ressuscitasse no minuto seguinte. Agora o resgate
monta o `_XlibComCosmicBackend` com o MESMO `xlib` dentro — ele volta a
ser o preferido no instante em que voltar a responder, e o
`exe_basename` volta junto. O que se perde enquanto o X está morto é o
mesmo de antes (a cascata é cega ao processo), e o
`window_detect_backend` publicado no `state_full` continua dizendo por
onde a leitura veio — é o que `backend_ve_nome_do_processo` lê para a
tela.
~~~~

## scripts/steam_viva.sh — o dono do critério «a Steam está viva» em shell (fundo-10, 06/12/2026)

O cliente (`steamrt64/steam`) ou o webhelper que ele pôs de pé, pelo `pgrep` (~10 ms, sem Python).
Sozinho, o script sai 0 com a Steam viva e 1 com a Steam fechada. Na unidade do guarda
(`assets/hefesto-steam-input-guard.service`):

- `--senao <comando…>`: com a Steam viva sai 3 («adiado», a rotina dos passos) sem subir o comando,
  que só adiaria depois do custo de um Python; fechada, o comando roda no lugar do script. Vai na
  frente dos passos 1, 2 e 4.
- `--marcar <comando…>`: o comando roda sempre, com `HEFESTO_STEAM_VIVA=1` quando a Steam está viva;
  o passo 3 (`proton_pin --manter`) faz então só a parte dos lançadores, que não depende da Steam.

O `disable_steam_input.sh` lê o critério daqui (`source` do arquivo ao lado), para a unidade e o
script nunca discordarem. O pacote que copia só o `disable_steam_input.sh` fica com o recuo, a mesma
linha do `pgrep`, que a régua `tests/unit/test_o_guarda_nao_sobe_python_com_a_steam_viva.py`
mantém igual à do `steam_viva.sh`.

Medido em 06/12/2026: 170 partidas do guarda num dia, ~3 s de CPU cada, todas adiadas com a Steam
aberta. No lar de mentira, a sentinela `--reparar` passou de 270 ms de CPU para 2 ms, e as opções
por jogo `--aplicar` de 187 ms para 2 ms.

## test_tres_controles_no_ficticio03_01

`tests/unit/test_tres_controles_no_ficticio03_01.py (docstring do módulo)`. O jogo via três controles, e um deles era espelho de espelho.

~~~~text
O QUE O USUÁRIO VIU, EM 10/08/2026
============================
Com a caixinha marcada, com a exceção armada e com o físico escondido, o controle
continuava dobrado no Ficticio03.

O QUE O `/dev/input` DO USUÁRIO TINHA, MEDIDO COM O JOGO ABERTO
=========================================================
Quatro aparelhos para UM controle físico::

    event2   Sony ... DualSense Wireless Controller       054c:0ce6   físico
    event6   DualSense Wireless Controller (Hefesto P1)   054c:0df2   nosso vpad
    event21  Microsoft X-Box 360 pad 0                    28de:11ff   Steam Input
    event23  Microsoft X-Box 360 pad 1                    28de:11ff   Steam Input

O `steam` (pid 3699757) era o único processo com `/dev/uinput` aberto além do
`input-remapper` do sistema, e o `pad 0` nasceu no MESMO segundo em que o daemon
logou ``steam_input_excecao_ativada appid=9967153`` (02:13:40). São **dois**
espelhos porque o Steam Input enxerga **dois** controles — o físico e o nosso
vpad — e faz um Xbox virtual para cada.

O env que o wrapper entregava ao Ficticio03 escondia só o `054c:0ce6`. Os espelhos
da Valve nunca estiveram em lista nenhuma deste projeto (`28de` não aparecia em
uma linha sequer do caminho de launch), então o jogo ficava com TRÊS: o nosso
vpad e os dois espelhos.

POR QUE ISTO EXPLICA O QUE JÁ FUNCIONAVA
========================================
A regra desta casa é que hipótese tem de explicar o que funcionava antes, senão
é contorno. Explica: até 09/08 a exceção do Steam Input **suspendia o nosso
vpad**. O Steam via um controle só, criava um espelho só, e o jogo via um. A
decisão de 09/08 (ESCONDER-EM-VEZ-DE-SAIR-01) manteve o vpad de pé para não
derrubar o jogador 2 do co-op junto — fechou aquela conta e reabriu esta pelo
outro lado. O invariante da JOGO-01 (25/07) é o mesmo dos dois lados: *"a
allowlist muda QUAL dispositivo o jogo vê, nunca QUANTOS"*.

O QUE **NÃO** SE FEZ, E POR QUÊ
===============================
A saída elegante seria ``SDL_GAMECONTROLLER_IGNORE_DEVICES_EXCEPT`` ("aceite só
o nosso vpad"). Está ERRADA aqui, e o motivo é de produto: tem de ser universal, com quatro
DualSense ou quatro controles de outra marca. Os externos são read-only por decisão de produto —
numeramos e
acendemos o LED, não os adotamos —, então eles chegam ao jogo POR SI, e um
`_EXCEPT` os apagaria todos. Ver `test_o_except_mataria_os_externos_do_usuario`.
~~~~
