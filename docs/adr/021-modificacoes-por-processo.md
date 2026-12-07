# ADR-021: modificações por processo

**Status:** aceito · **Data:** 2026-10-09
**Supera:** o [ADR-017](017-plugin-system.md) para tudo o que se instala de fora. O ADR-017 segue
valendo para a receita local de quem escreve o próprio plugin.

## Contexto

O único canal de código de terceiro era o plugin do ADR-017: um `.py` solto, carregado DENTRO do laço
do serviço, sem manifesto, sem versão de API, sem permissão, sem origem e sem isolamento.

Medido em 09/10/2026 com um plugin cujo `on_tick` dorme 200 ms: cada tique do laço levou 200 a 201 ms,
contra 16,7 ms a 60 Hz. O vigia do `PluginsSubsystem` só desliga um plugin depois de três tiques lentos,
e um `while True` num gancho nunca devolve: o vigia nem chega a rodar. Os controles de todos os
jogadores congelam juntos.

O IPC principal (`daemon/ipc_server.py`) também não serve de porta para terceiro. Ele é pergunta e
resposta, não empurra evento, não sabe quem pergunta, e cada método vale tudo.

## Decisão

Uma modificação é uma pasta com o manifesto `hefesto-mod.json` na raiz. Quando a modificação leva código, ele
roda como **processo filho do serviço** e fala com o serviço só pela **porta das modificações**, com as
permissões que a pessoa aceitou.

1. **O manifesto** (`mods/manifesto.py`) é JSON lido por pydantic com `extra="forbid"`. É JSON porque o
   projeto aceita Python 3.10, que não tem `tomllib`.
   - Campos: `id`, `nome`, `versao`, `api` (faixa como `">=1,<3"`), `hefesto`, `licenca` (SPDX), `descricao`,
     `aviso`, `icone`, `cor`, `tipos`, `processo`, `preparar`, `desfazer`, `permissoes`, `opcoes`, `agora`,
     `conexoes`, `parar_tudo`, `chave`, `acoes`, `aparelhos_acoes`, `aparelhos_controles`, `lancador`, `tema`,
     `aparelhos`, `substitui`, `leva_dados`, `estilos`, `receitas_de_ambiente`, `modos_de_aba`, `abas`,
     `pagina`, `portas` e `carregador` (o que cada
     um declara está na [porta](../protocol/porta-das-modificacoes.md)).
   - `tipos` é um ou mais de `processo`, `lancador` e `tema` (o `perfil` saiu em 29/11/2026: nada o lia). O tipo
     `processo` anda com o bloco `processo`, e o `lancador` com o bloco e a permissão `lancador` (os campos do
     bloco estão na [porta](../protocol/porta-das-modificacoes.md)).
   - Fora da faixa de `API_DAS_MODIFICACOES = 2`, a modificação não sobe. A recusa é uma frase:
     ««Nome» pede a porta >=3, e este Hefesto fala a 2.» A 2 (19/10/2026) acrescentou o `aviso` e o
     `lancador.jogos`.
   - `opcoes` é o bloco das escolhas que a tela mostra no ajuste de cada modificação, com os tipos
     `escolha`, `ligado`, `numero`, `cor`, `deslizante`, `jogos`, `css`, `endereco`, `por_botao`, `livre`,
     `importar` e `memoria`.
2. **As permissões**, uma palavra cada, aparecem antes de ligar:
   - `ler:<tópico>`, um por tópico da porta: `ler:estado`, `ler:botoes`, `ler:entradas`, `ler:movimento`, `ler:luz`,
     `ler:bateria`, `ler:conexao`, `ler:jogo.vibracao`, `ler:jogo.gatilho`, `ler:jogo.haptica`,
     `ler:jogo.som`, `ler:microfone.nivel`, `ler:jogo.identidade`, `ler:jogo.memoria`, `ler:jogo.tela`,
     `ler:jogo.estilo`, `ler:jogo.acessorio`, `ler:perfil.jogo`, `ler:modo.aba`, `ler:acessorios.gesto` e
     `ler:sistema.som`;
   - `escrever:luz`, `escrever:vibracao`, `escrever:gatilho`, `escrever:haptica`, `escrever:som`,
     `escrever:leds`, `escrever:corpo`, `escrever:alto_falante` e `escrever:mira`;
   - `rede:nenhuma`, `rede:maquina` (desde 05/12/2026), `rede:local` e `rede:internet`;
   - `publicar:jogo.acessorio`, `publicar:acessorios.estado`, `pedir:luz.pulso`, `pedir:lancador.abrir` e
     `pedir:acessivel`;
   - `bluetooth`, `lancador`, `tema`, `aparelhos` e `jogos`.

   Toda escrita leva o `uniq`, porque escrever em todos é proibido (BROADCAST-PROIBIDO-01). Nota de 29/11/2026: até
   01/11/2026 a escrita nunca entrava num canal que o jogo estivesse escrevendo naquele controle, e isso caducou. Em
   cada canal vale o pedido mais forte, do jogo ou de uma extensão, sem dono fixo (`FonteDeFora` e
   `EMPATE_DO_BRILHO` em `daemon/subsystems/tato_vivo.py`; a Origem é a D-2410-A-PORTA-ENTREGA-AS-ENTRADAS-DE-CADA-CONTROLE-EM-TODO-MODO). Só o Modo
   Nativo recusa toda escrita. O contrato está em «O teto e o mais forte», na porta. Uma atualização que pede
   permissão nova desliga a modificação até o novo «sim».
3. **A porta** é `$XDG_RUNTIME_DIR/hefesto-dualsense4unix/mods.sock`, com modo `0600`, e nunca o socket
   principal. O contrato está em [porta-das-modificacoes.md](../protocol/porta-das-modificacoes.md).
   - A entrada exige duas coisas: a ficha aleatória de cada execução e o `SO_PEERCRED` do processo que o
     supervisor criou (ou de um descendente dele).
   - Cada assinatura é uma fila do barramento que descarta o evento mais antigo. Uma modificação lenta
     perde eventos velhos e nunca atrasa o tique.
4. **O supervisor** (`mods/supervisor.py`) obedece ao registro `mods.json`.
   - Cada filho roda num grupo próprio, com `PR_SET_PDEATHSIG`.
   - **Com `bwrap`**, o filho roda numa caixa:
     - a raiz é só de leitura e a `HOME` nasce vazia;
     - o código é só de leitura e os dados são graváveis;
     - do diretório de execução da sessão aparece só a porta, com ou sem `XDG_RUNTIME_DIR` no ambiente;
     - os processos ficam num espaço de PID, IPC, UTS e cgroup próprios: o que a modificação abrir
       morre com a modificação;
     - `--unshare-net` entra quando a rede é `nenhuma`; com rede e com o `pasta` no `PATH`, a caixa
       ganha um espaço de rede próprio (`--no-map-gw`, `-D none`), e do `127.0.0.1` da casa só as
       `portas` do manifesto: `-T`/`-U` para cada `da_casa` (o servidor de aparelhos da máquina) e `-t`/`-u` em
       `127.0.0.1/<porta>` para cada `para_a_casa` (a ponte que os jogos usam); toda outra porta, o
       socket abstrato (X11, D-Bus) e o gateway seguem fechados. A ponte que outro programa já ocupa
       fica de fora, e a extensão abre. Dentro do `pasta` o `bwrap` devolve o `uid` e o `gid` de quem
       roda: com o `uid` 0 do espaço de usuário do `pasta`, o barramento do sistema recusava o BlueZ
       (medido em 14/11/2026). Sem o `pasta`, a caixa fica no espaço de rede da casa;
     - só entra o que está na lista: `/usr`, `/etc` (com o `/etc/machine-id` vazio) e os links de
       `/bin`, `/sbin` e `/lib*` quando o alvo também entra, além do código, dos dados e da porta;
       `/var`, `/sys`, `/run`, `/mnt`, `/media`, `/srv` e `/home` nascem vazios (nem o diário do
       sistema, nem socket de `/run`, nem o endereço de controle ou de placa de rede alcança a
       extensão; medido em 19/11/2026). Volta só o que a permissão pede: com `bluetooth`, o
       `/sys/class/bluetooth`, o soquete do proxy do BlueZ no lugar do `/run/dbus` (nota de 29/11/2026 abaixo) e uma pasta sintética no lugar de
       `/sys/bus/hid/devices`, só com os links dos HID do rádio (barramento `0005`) e os do
       VID:PID declarado e aceito (o teclado, o mouse e o controle pelo cabo ficam fora; os links
       apontam para fora da caixa, e o `uevent` e o `HID_UNIQ` dos outros não se leem; medido em
       20/11/2026); o `/run/udev`,
       os nós dos aparelhos declarados e, do `/sys`, cada aparelho declarado (também o
       `pela_porta`, cujo nó fica fora) com `aparelhos`: o USB vem pelo hub, vivo, com os outros
       aparelhos do hub cobertos, para o adaptador que sai do USB e volta na mesma porta seguir à
       vista (medido em 20/11/2026 com o Pareado). O hub vivo mostraria o aparelho ligado depois
       da abertura e o coberto que sai e volta (a montagem que o cobria sai com o nó que morreu).
       A vigia, acordada pelo uevent do kernel (e a cada volta do registro, de reserva), confere
       os filhos de cada hub (o `inode` do coberto, que o kernfs nunca repete, e o VID:PID do
       declarado) e cobre por dentro, sem reabrir, o que a caixa não cobre: um processo à parte
       entra no espaço de montagem da extensão e no de usuário dono dele (`NS_GET_USERNS`, sem
       privilégio na máquina) e monta um `tmpfs` só de leitura por cima; a mesma vigia refaz a
       pasta sintética do HID. Com o `bwrap` 0.8.0 ou mais novo, e não setuid, a caixa nasce com
       `--unshare-user --disable-userns`: a extensão não abre espaço de usuário, e com ele um de
       montagem que a cobertura não alcançaria (também dentro do `pasta`, com rede, DNS e a
       cobertura de pé; medido em 20/11/2026 com o `pasta` de 20/02/2024). A caixa reabre só de reserva, com o motivo no
       diário do serviço (`mods_caixa_reabre`): `cobertura_falhou`, `hub_saiu` e `escape` (no
       `bwrap` sem a opção, um processo da caixa noutro espaço de montagem). Medido em
       20/11/2026: liga A, liga B, tira A, religa A e o rádio que sai e volta, nenhuma
       reabertura (com a reabertura eram três para os quatro primeiros), cerca de 15 ms do
       aparelho nascer à cobertura; quatro `RESET;` seguidos, nenhuma. Limite: nesses cerca de
       15 ms a extensão vê o aparelho novo, e a que abre a pasta dele na janela e guarda o fd
       segue lendo aquele aparelho depois da cobertura (o fd guardado na fila de um socket nem
       aparece no `/proc`, e a varredura não fecharia o caso); o `/run/systemd/resolve` (e o
       alvo do
       `/etc/resolv.conf`) com rede;
     - o executável que mora fora da lista (o `python3` de um venv) roda pelo alvo real; o que mora
       no `/opt` leva a pasta do programa;
     - a caixa do leitor e do fixador do lançador cobre o `/run` inteiro; os discos seguem à vista,
       porque o leitor lê a biblioteca de jogos no disco em que estiver;
     - com `jogos`, cada pasta `steamapps` das bibliotecas da Steam aparece só de leitura, e o
       `HEFESTO_MOD_JOGOS` as lista.
   - **Sem `bwrap`**, a extensão fica «recusada» («Falta o bwrap»), e nenhum processo nasce; o
     leitor e o fixador do lançador também não abrem. Só a chave «Rodar sem caixa» da extensão,
     gravada no registro (`sem_caixa`, pelo `mod sem-caixa <id>`), a abre solta, e o estado diz isso.
     O `install.sh` traz o `bubblewrap` nas três famílias, e o `doctor` avisa quando ele falta.
   - Um filho que cai volta três vezes, esperando 1, 2 e 4 s. Na quarta queda ele fica «parou», com a
     última linha do diário, e só volta quando a pessoa o liga de novo ou o atualiza.
   - Parar é mandar `SIGTERM` ao grupo do PID criado e, no fim do prazo, `SIGKILL`. Nunca por nome. Na
     caixa, o `bwrap` não repassa o sinal: o `SIGTERM` o encerra, e o kernel encerra junto tudo o que
     estava dentro.
   - A instância isolada (`--fake`, ou qualquer socket de nome próprio) não abre as modificações: a instância
     divide a casa com o serviço de verdade.
5. **A linha de comando** é `hefesto-dualsense4unix mod instalar|atualizar|listar|permissoes|ligar|desligar|remover`.
   - **De git**, a modificação vem por `git clone --depth 1`, com `GIT_TERMINAL_PROMPT=0` e as
     credenciais que a máquina já tem. O Hefesto nunca guarda senha.
   - **De uma pasta**, a origem é «local».
   - O commit instalado é a identidade da modificação.
   - «Oficial» exige uma tag assinada que o `git verify-tag` confere contra `CHAVES_OFICIAIS`, a lista
     de chaves que o produto carrega. O endereço sozinho não basta. Hoje a lista está vazia, então nada
     instala como «oficial» até o time publicar a chave.
   - **A de git se atualiza sozinha** (19/10/2026). O supervisor pergunta ao endereço, pelo
     `git ls-remote` e sem baixar, se o `ref` tem commit novo, no intervalo da linha do registro
     (`intervalo_da_atualizacao_s`, seis horas por padrão; `atualiza_sozinha: false` desliga). Havendo,
     chama o mesmo `atualizar` do «Atualizar»: a viva para, troca e volta. A versão que pede permissão
     nova, ou cuja tag deixou de conferir com a chave oficial, não troca o código: a linha guarda
     `versao_esperando` e espera o «Atualizar». A origem «local» nunca pergunta ao git, e sem rede a
     extensão fica como está.
6. **Cada modificação ocupa três lugares**, todos em `utils/xdg_paths.py` e no censo de
   `utils/memoria_dos_controles.py`:
   - o código, em `~/.local/share/hefesto-dualsense4unix/mods/<id>/`;
   - os dados e o diário, em `~/.local/state/hefesto-dualsense4unix/mods/<id>/`;
   - a linha no registro, em `~/.config/hefesto-dualsense4unix/mods.json`.

   `mod remover` para o processo, apaga e confere: só fecha verde quando os três lugares estão vazios.

A porta não sabe de transporte: vale por cabo e por rádio, e cada evento e cada escrita levam o
`uniq`. A escrita chega a qualquer controle, de P1 a P4. A leitura da versão 1 é a do controle do posto,
porque é só ele que o barramento publica.

## Consequências

- Um `while True` numa modificação gasta o processo da modificação, não o tique do serviço.
- As escritas passam pelos mesmos handlers do IPC (`led.set`, `rumble.set`, `trigger.set`). A política
  de cada canal (Modo Nativo, alvo fora da mesa, teto da vibração) continua com um dono só.
- O que a caixa garante depende do `bwrap` da máquina. Sem ele, a extensão não abre; com a chave
  «Rodar sem caixa», só a porta confere as permissões: o processo roda com tudo o que a pessoa pode,
  inclusive o socket principal.
- Na caixa, `rede:local` e `rede:internet` abrem a mesma rede: só `rede:nenhuma` é imposta. O «sim»
  diz o que abre: com o `pasta`, a internet e as `portas` pelo nome de cada uma; sem ele, a caixa fica
  no espaço de rede da casa, e a frase diz que a rede inclui a internet e os serviços desta máquina,
  inclusive o controle pelo protocolo do protocolo UDP dos mods.
- Com o `pasta`, a extensão alcança no `127.0.0.1` da casa só a porta declarada: o servidor de aparelhos que a
  pessoa mudou de porta na máquina fica fora até a extensão declarar a porta nova.
- Nota de 29/11/2026, sobre o `bluetooth` na caixa. Desde 25/11/2026 a extensão com `bluetooth` não recebe o
  `/run/dbus` nem o barramento do sistema: o supervisor abre, por extensão, um `xdg-dbus-proxy` com o
  `FILTRO_DO_BLUEZ` (`integrations/bluez_dbus.py`) e monta o soquete dele na caixa em
  `/run/dbus/system_bus_socket`, avisado pela `DBUS_SYSTEM_BUS_ADDRESS` (`mods/supervisor.py`). O proxy só vê o
  `org.bluez`; passam a leitura dos objetos e das propriedades, o `Connect` e o `Disconnect` do aparelho, a
  descoberta e as leituras, escritas e notificações do GATT; `RemoveDevice`, `Set` e `Pair` ficam barrados, e o cliente
  que ignora a variável não acha o barramento. Sem o `xdg-dbus-proxy` a extensão com `bluetooth` não abre. O detalhe
  está na [porta](../protocol/porta-das-modificacoes.md), em «O Bluetooth da extensão».
