# O BlueZ corrigido

O BlueZ do Ubuntu 24.04 e do Pop!_OS 24.04 é o 5.72, que trava com vários
controles pelo Bluetooth. O Hefesto oferece um BlueZ 5.88 com duas correções
próprias, as correções de segurança que a distro publica e as do master do BlueZ
que vieram depois do 5.88. O instalador e o
`hefesto-dualsense4unix doctor` mandam para cá quando o BlueZ da máquina não as
tem.

## Em uma linha

Na pasta do clone (instalação pelo `./install.sh`; quem instalou por pacote clona antes, com
`git clone https://github.com/Hefesto-Team/hefesto-dualsense4unix.git`):

```bash
scripts/construir_bluez_backport.sh
```

Constrói o `5.88-0ubuntu0.1~hefesto24.04.7` e entrega `libbluetooth3`, `bluez`
e `bluez-cups`, com o `SHA256SUMS`, em
`~/.cache/hefesto-dualsense4unix/bluez-backport/`, onde o instalador procura.
**Não instala nada e não usa sudo.** Com as dependências de build presentes,
leva uns três minutos. Depois, rode `./install.sh` de novo.

## De onde vem cada peça

| Peça | De onde | Quem fixa |
|---|---|---|
| o BlueZ 5.88 | `kernel.org/pub/linux/bluetooth/` | SHA-256 em `assets/bluez-backport/BASELINE` |
| o empacotamento `5.85-4ubuntu0.1` do Ubuntu 26.04 | Launchpad | SHA-256 em `assets/bluez-backport/BASELINE` |
| as correções da casa (`hefesto-0001` e `0002`) | `assets/bluez-backport/patches/` | o SHA-256 do `device.c` que cada revisão produz, no `BASELINE` |
| as correções do upstream (do `hefesto-0003` ao `0014` na revisão 5, do `hefesto-0015` ao `0041` na 7) | `git format-patch` do master do BlueZ | o commit e o SHA-256 de cada uma, na linha `UPSTREAM_` do `BASELINE`; o commit de cima do master conferido, no `MASTER_CONFERIDO_R7` |
| o changelog das revisões | `assets/bluez-backport/debian/changelog.hefesto` | a versão alvo, conferida pelo `dpkg-parsechangelog` |

A revisão 5 nasceu sobre o 5.87, e a 3 e a 4 sobre o 5.86: as chaves com o
sufixo `_R3`, `_R4` e `_R5` do `BASELINE` guardam o que difere das chaves, e o
script as lê antes da chave comum.

O empacotamento do 5.85 pede ajustes para servir ao 5.86, ao 5.87 e ao 5.88, e
o script os faz:

1. o patch `0013-transport-Fix-set-volume-failure-with-invalid-device.patch`
   sai da `series` (a API de volume foi refeita no 5.86);
2. o `btmgmt.1` sai do `debian/bluez.manpages` (o 5.86 não o gera);
3. seis páginas de manual novas do 5.86 entram nele;
4. no 5.87, a linha de contexto do `ubuntu_error_restart.patch` ganha o
   `CAP_NET_RAW` que a unit do upstream passou a pedir (o que o patch muda, o
   `Restart=on-failure`, segue igual);
5. no 5.87, o `0012-src-device-Fix-stored-gatt-cache-DB-Hash-value-not-u.patch`
   sai da `series`, porque o upstream já o traz;
6. no 5.87, o pacote `bluez-hcidump` sai do `debian/control`, porque o upstream
   tirou o `hcidump` (o `btmon` segue no `bluez`);
7. no 5.87, a página `btsnoop.7` entra no `debian/bluez.manpages`;
8. no 5.88, as cinco páginas novas (`bluetoothctl-cs.1` e as do Channel
   Sounding e do Ranging) entram no `debian/bluez.manpages`;
9. no 5.88, o `gatttool` sai do `debian/bluez.install` e a página dele do
   `debian/bluez.manpages`, porque o upstream tirou o `attrib/`.

Os três primeiros param o script se não acharem o alvo. Do quarto em diante,
cada um pergunta ao fonte se a mudança dele existe ali.

## As duas correções da casa

### `hefesto-0001-input-keep-bond-on-virtual-cable-unplug-5.87.patch`

Em `profiles/input/device.c`, `virtual_cable_unplug()`. O Pro Controller e o
8BitDo mandam um «Virtual Cable Unplug» ao desligar, e o BlueZ apagava o
pareamento a cada queda. A correção mantém o pareamento e o aparelho.
`BLUEZ_HID_UNPLUG_REMOVES_BOND=1` no ambiente do serviço devolve o
comportamento original. A versão `-5.87` é a mesma correção sobre o
`device_remove_bonding(…, BDADDR_BREDR)` do 5.87; a sem sufixo é a do 5.86,
que a revisão 3 e a 4 usam.

### `hefesto-0002-input-drop-report-on-eagain.patch`

Em `profiles/input/device.c`, nas funções `hidp_send_*`. Com o buffer de envio
do Bluetooth cheio por um instante, a escrita devolve EAGAIN, e o BlueZ
original respondia desconectando o controle: **um engasgo derrubava o
controle**. Com a correção:

- com EAGAIN, **aquele relatório é descartado e contado, e o controle fica**.
  Vale para a saída e para os pedidos `SET_REPORT` e `GET_REPORT`, que
  continuam respondendo EIO ao kernel;
- o diário ganha no máximo uma linha por segundo por aparelho, com o total:
  `BT socket write error: Resource temporarily unavailable (11): report dropped, 1001 so far`;
- com erro definitivo (ENOTCONN, EPIPE, ECONNRESET, escrita parcial, canal
  ausente) nada muda: o controle cai como antes.

Para ver os descartes: `journalctl -u bluetooth | grep 'report dropped'`.

## As correções do upstream

O 5.88 (05/11/2026) já traz os doze commits da tabela abaixo, conferidos por
`git merge-base --is-ancestor <commit> 5.88`: na revisão 6 eles saem da série
(a linha `NO_UPSTREAM_R6` do `BASELINE`), e a série fica só com as duas
correções da casa, que aplicam sem fuzz porque o `device.c` do 5.88 é o do
5.87. A tabela é a da revisão 5.

O 5.87 é a estável mais nova, mas saiu antes de uma leva de consertos de
segurança do master. A revisão 5 leva os que tocam o que a distro já corrigiu,
cada um pelo patch do próprio commit:

| Patch | Commit | O que conserta |
|---|---|---|
| `hefesto-0003-adapter-Fix-crash-on-dev_disconnected.patch` | `5bc6aa79e` | o uso depois de liberar em `dev_disconnected` que o 5.87 trouxe |
| `hefesto-0004-a2dp-Fix-loading-of-remote-SEP-from-cache.patch` | `b7d71e506` | a regressão do cache SEP do A2DP |
| `hefesto-0005-sdp-xml-Fix-crash-caused-by-type-confusion-when-pars.patch` | `985e643d7` | CVE-2026-80185, o XML de SDP |
| `hefesto-0006-avrcp-Fix-Out-of-Bounds-Read-in-AVRCP-GetFolderItems.patch` | `bd8989620` | CVE-2026-75032, o `GetFolderItems` |
| `hefesto-0007-avrcp-Fix-media-folder-name-not-being-set.patch` | `580881498` | o nome da pasta que o 0006 deixa vazio |
| `hefesto-0008-eir-Fix-stack-buffer-overflow-when-parsing-the-remot.patch` | `381b5d0d2` | CVE-2026-80186, o nome remoto no EIR |
| `hefesto-0009-all-Fix-typo-in-AVRCP_ATTRIBUTE_ILEGAL.patch` | `73ccf6d83` | o nome que o 0011 usa (sem o `tools/parser`, que o tarball não traz) |
| `hefesto-0010-adapter-clear-discovery_found-list-before-discovery_.patch` | `7e3212fa2` | uso depois de liberar ao remover o adaptador |
| `hefesto-0011-avrcp-Fix-out-of-bounds-parsing-of-ListPlayerAttribu.patch` | `b21c216d5` | CVE-2026-85218, o `ListPlayerAttributes` |
| `hefesto-0012-avrcp-Fix-out-of-bounds-read-parsing-attribute-lists.patch` | `f0ddbc7aa` | as listas de atributos do AVRCP |
| `hefesto-0013-adapter-remove-the-devices-from-the-list-before-free.patch` | `eb82d81bf` | uso depois de liberar ao remover o adaptador (só o contexto muda no 5.87) |
| `hefesto-0014-adapter-Fix-crash-on-short-start-discovery-reply.patch` | `a734b0605` | a resposta curta do início da varredura |

O CVE-2026-19774 (a2dp, `912f5efb0`) já vem no 5.87.

O changelog da revisão escreve duas linhas que o doctor lê:

- `Leva do upstream: <commits>`: com o `5bc6aa79e` na revisão, o 5.87 da casa passa
  pelo teto que barra o 5.87 de fora;
- `Cobre a segurança da distro até: <versão>`: a versão do bluez da distro cujas
  correções a revisão já leva.

## As correções do master depois do 5.88 (revisão 7)

O upstream não publicou o 5.89, e o master trouxe, depois do 5.88, uma leva de
consertos de memória e de entrada malformada. A revisão 7 leva, na ordem do
master, os que curam o que o pacote entrega (o `bluetoothd` e a
`libbluetooth3`), e os testes do `unit/` que o upstream escreveu para esses consertos, que
o `make check` roda. O commit de cima do master conferido fica no
`MASTER_CONFERIDO_R7` do `BASELINE`. Ficam de fora o que é função nova, o
`obexd` (o pacote da casa não o entrega), a ordem de bytes que não muda nada em
máquina little-endian e o que muda conduta sem ser segurança. Nenhum toca o
`profiles/input`, e o `device.c` sai o mesmo da revisão 6.

| Patch | Commit | O que conserta |
|---|---|---|
| `hefesto-0015-shared-timeout-Fix-use-after-free-when-a-timeout-rem.patch` | `70197a083` | o uso depois de liberar do temporizador que se remove (`shared/timeout`) |
| `hefesto-0016-shared-gatt-Validate-Read-By-Type-responses.patch` | `02acfdbe0` | a resposta Read By Type malformada |
| `hefesto-0017-unit-test-gatt-Add-malformed-Read-By-Type-response-t.patch` | `730d0138b` | os testes do 0016 |
| `hefesto-0018-shared-gatt-client-Fix-handling-of-short-notificatio.patch` | `2d41b1aab` | a notificação curta do gatt-client |
| `hefesto-0019-unit-test-gatt-Add-short-notification-test.patch` | `ea2ab6628` | o teste do 0018 |
| `hefesto-0020-shared-att-Add-Read-Multiple-Variable-Length-opcodes.patch` | `0c2f60273` | os opcodes do Read Multiple de tamanho variável, que o 0021 e o 0022 conferem |
| `hefesto-0021-shared-gatt-client-Fix-parsing-Read-Multiple-Variabl.patch` | `3b15e6d5b` | a leitura além do PDU no Read Multiple de tamanho variável |
| `hefesto-0022-shared-gatt-client-Check-value-lengths-before-readin.patch` | `bf1fd8831` | o tamanho conferido antes de ler o Database Hash e as propriedades estendidas |
| `hefesto-0023-unit-test-gatt-Add-Read-Multiple-Variable-Length-tes.patch` | `aa4f5ce97` | os testes do 0021 |
| `hefesto-0024-shared-att-Use-util_iov-helpers-to-build-and-parse-P.patch` | `8d0c7e9ef` | o `att` lendo o PDU pelos ajudantes `util_iov`, que conferem o tamanho |
| `hefesto-0025-shared-gatt-server-Use-util_iov-helpers-to-build-and.patch` | `121ee5d9c` | o mesmo no `gatt-server`: pedido curto vira Invalid PDU |
| `hefesto-0026-shared-gatt-helpers-Use-util_iov-helpers-to-build-an.patch` | `414080ffd` | o mesmo no `gatt-helpers`: o iterador não lê além do PDU |
| `hefesto-0027-shared-gatt-client-Use-util_iov-helpers-to-build-and.patch` | `b25e8e5d5` | o mesmo no `gatt-client` |
| `hefesto-0028-unit-test-gatt-Add-malformed-PDU-tests.patch` | `bd9f53de7` | os testes de PDU malformado |
| `hefesto-0029-shared-gatt-server-Fix-authorize-callback-getting-ha.patch` | `e927cda1b` | o handle certo no authorize da escrita |
| `hefesto-0030-shared-gatt-server-Fix-double-response-on-prepare-wr.patch` | `6766a8172` | a resposta dupla do Prepare Write |
| `hefesto-0031-shared-gatt-server-Fix-return-value-of-handler-regis.patch` | `0de968d4f` | o retorno do registro dos handlers |
| `hefesto-0032-shared-att-Fix-reference-leak-on-signature-verificat.patch` | `ebd56ce3f` | a referência que vazava na assinatura recusada |
| `hefesto-0033-shared-att-Fix-signature-length-subtracted-once-per-.patch` | `8f8bbbff3` | o tamanho da assinatura descontado uma vez só |
| `hefesto-0034-shared-gatt-db-Use-util_iov-helpers-to-build-and-par.patch` | `c37508359` | o `gatt-db` pelos ajudantes `util_iov` |
| `hefesto-0035-shared-hog-Use-util_iov-helpers-to-parse-characteris.patch` | `628a84f21` | o `hog` (o HID por BLE) pelos ajudantes `util_iov` |
| `hefesto-0036-shared-micp-Fix-reading-Mute-State-from-an-empty-not.patch` | `ebc4876e8` | a notificação vazia do `micp` |
| `hefesto-0037-shared-gatt-client-Support-pending-GATT-helper-reque.patch` | `4be786143` | o pedido pendente que o 0038 e o 0039 usam |
| `hefesto-0038-shared-gatt-client-Track-pending-Server-Features-rea.patch` | `2e6bb945d` | o uso depois de liberar na leitura do Server Features |
| `hefesto-0039-shared-gatt-client-Track-pending-discovery-Database-.patch` | `20ffd285b` | o uso depois de liberar na leitura do Database Hash (portado: o contexto do teste nasce num commit que fica de fora) |
| `hefesto-0040-advertising-Fix-double-free-in-client_free.patch` | `de977a4eb` | a liberação dupla em `client_free` do advertising |
| `hefesto-0041-avdtp-Fix-use-after-free-in-connection_lost.patch` | `43de1efcb` | o uso depois de liberar em `connection_lost` do avdtp |

Quando o 5.89 sair, o atualizador para no «revisar»: os commits do master depois
do 5.88 reescrevem as linhas de parte da série (no master de 04/12, 12 dos 27 não
aplicam nem saem ao contrário), e a casa confere cada `UPSTREAM_` com
`git merge-base --is-ancestor <commit> 5.89` antes de tirá-los da série, como a
revisão 6 fez com os da 5.

## Uma revisão nova

O doctor avisa quando a distro publica um bluez maior que o da linha «Cobre…»:
a correção da distro não chega, porque o apt não a aplica por cima do backport.
Para levar a correção:

1. leia o changelog da versão nova da distro (`apt changelog bluez`) e ache, no
   master do BlueZ, o commit de cada CVE;
2. confira que o upstream da revisão não o tem (`git merge-base --is-ancestor <commit> 5.88`)
   e exporte com `git format-patch --no-signature -1 <commit>` como o próximo
   `hefesto-NNNN`, sem as linhas de coautoria da mensagem (o projeto não
   versiona trailer; o diff fica o do upstream);
3. acrescente no `BASELINE` a linha `UPSTREAM_hefesto-NNNN=<commit> <sha256>`, a
   lista `PATCHES_R<n>` e `REVISAO_ULTIMA=<n>`;
4. abra no `changelog.hefesto` a entrada `~hefesto24.04.<n>` com os CVE, a linha
   «Leva do upstream» e a «Cobre a segurança da distro até» com a versão nova;
5. rode o script e o teste
   [`test_o_bluez_da_casa_leva_as_correcoes_de_seguranca.py`](https://github.com/Hefesto-Team/hefesto-dualsense4unix/blob/c0d5ee7b0f/tests/unit/test_o_bluez_da_casa_leva_as_correcoes_de_seguranca.py).

## As revisões

| Versão | O que tem |
|---|---|
| `~hefesto24.04.1` | o 5.86 sobre o empacotamento do 26.04 |
| `~hefesto24.04.2` | mais o `hefesto-0001`, mantendo o pareamento |
| `~hefesto24.04.3` | o `hefesto-0001` também mantém o aparelho; reconstrói com `--revisao 3` |
| `~hefesto24.04.4` | mais o `hefesto-0002`; reconstrói com `--revisao 4` |
| `~hefesto24.04.5` | o 5.87 com as correções do upstream, cobrindo a distro até o `5.72-0ubuntu5.8`; reconstrói com `--revisao 5` |
| `~hefesto24.04.6` | o 5.88, que já traz as correções do upstream da revisão 5, cobrindo a distro até o `5.72-0ubuntu5.8`; reconstrói com `--revisao 6` |
| `~hefesto24.04.7` | o 5.88 com as correções do master depois do 5.88 (do `hefesto-0015` ao `0041`), cobrindo a distro até o `5.72-0ubuntu5.8`; é a que o script constrói |

## O que o script faz

1. baixa o BlueZ e o empacotamento e confere os dois SHA-256, com tempo máximo
   para cada download;
2. monta a árvore do zero em `~/.cache/hefesto-dualsense4unix/bluez-obra/`
   (duas corridas dão a mesma árvore), conferindo o commit e o hash de cada
   patch do upstream;
3. aplica a série com o `dpkg-source`, sem tolerância, e confere o hash do
   `device.c`;
4. prova o `hefesto-0002` no fonte baixado ([A prova sem rádio](#a-prova-sem-rádio));
5. confere as dependências de build com o `dpkg-checkbuilddeps`;
6. roda `dpkg-buildpackage -b -us -uc` e o `make check` do BlueZ;
7. entrega os três `.deb`, o `SHA256SUMS` e um `ORIGEM.txt` com os hashes de
   tudo o que entrou, e confere no `bluetoothd` construído a marca de cada
   correção da casa.

| Opção | O que faz |
|---|---|
| (nenhuma) | constrói a última revisão; se a revisão já está no cache e confere, sai sem baixar nem compilar |
| `--forcar` | reconstrói mesmo pronto |
| `--sem-unit` | pula o `make check` |
| `--preparar` | só os passos 1 a 4 |
| `--mordida ARQ` | só o passo 4, sobre o `device.c` indicado |
| `--revisao N` | uma revisão antiga; exige `HEFESTO_BLUEZ_CACHE` apontando para fora do cache que o instalador lê |
| `HEFESTO_BLUEZ_JOBS=N` | compila com N processos (o padrão é um por núcleo) |

Códigos de saída: 0 certo · 2 uso · 3 falta dependência · 4 fonte não confere ·
5 a série não aplica · 6 a prova falhou · 7 build · 8 teste do BlueZ.

## Dependências de build

Se faltar alguma, o script lista o que o `dpkg-checkbuilddeps` disse e sai com
3. Instale e rode de novo:

```bash
cd ~/.cache/hefesto-dualsense4unix/bluez-obra/bluez-5.88
sudo mk-build-deps -ir debian/control
```

## A prova sem rádio

`assets/bluez-backport/prova/eagain.c` recorta do `device.c` a
`struct input_device` e as `hidp_send_*`, e as roda contra um `socketpair` não
bloqueante, cheio até o kernel devolver EAGAIN, o mesmo erro do Bluetooth:

| Cenário | BlueZ original (5.86 e 5.87) | com o `hefesto-0002` |
|---|---|---|
| 1001 saídas com o buffer cheio | desconectado 1001 vezes, 1001 linhas no diário | nenhuma desconexão, 1001 descartes, 2 linhas |
| `SET_REPORT` / `GET_REPORT` com o buffer cheio | desconectado | fica; o kernel recebe EIO |
| EPIPE, ENOTCONN, sem canal | desconectado | desconectado |

Na pasta do clone:

```bash
scripts/construir_bluez_backport.sh --mordida tests/fixtures/bluez-5.87/device.c
```

O `tests/fixtures/bluez-5.87/device.c` e o [`bluez-5.86/device.c`](https://github.com/Hefesto-Team/hefesto-dualsense4unix/blob/c0d5ee7b0f/tests/fixtures/bluez-5.86/device.c)
são os do BlueZ, byte a byte. O [`recorte`](https://github.com/Hefesto-Team/hefesto-dualsense4unix/tree/c0d5ee7b0f/tests/fixtures/bluez-5.87/recorte) guarda, dos
outros arquivos que a série toca, só os trechos em volta de cada pedaço (o fonte
inteiro passaria de 600 kB). O
[`test_o_backport_do_bluez_e_reproduzivel.py`](https://github.com/Hefesto-Team/hefesto-dualsense4unix/blob/c0d5ee7b0f/tests/unit/test_o_backport_do_bluez_e_reproduzivel.py) confere a série, os
hashes, a árvore sem rede e a prova.

Dos testes do BlueZ, o `unit/test-mesh-crypto` reprova numa máquina que
desliga o `algif_aead` do kernel (a mitigação do CVE-2026-31431),
porque o AES-CCM pela AF_ALG some. O teste não toca o `profiles/input`. O
script só o perdoa depois de conferir, na hora, que o `algif_aead` está
ausente, e diz «NÃO MEDIDO»; qualquer outra falha reprova.

## Instalar

Quem instala é o `./install.sh`. Ele confere as marcas das correções no
`bluetoothd` que está rodando; se faltar alguma, ou se a versão estiver abaixo
do alvo, confere o `SHA256SUMS`, grava as versões anteriores em
`VERSOES-ANTERIORES.txt` (é por as versões que o `./uninstall.sh --restore-bluez`
volta) e instala os três `.deb` juntos. A instalação reinicia o Bluetooth, e os
controles caem até reconectar.

Com o backport instalado, o mesmo passo grava o pino do apt
`assets/bluez-backport/apt/hefesto-bluez.pref` em
`/etc/apt/preferences.d/hefesto-bluez`: toda versão com `~hefesto` dos três
pacotes do `src:bluez` fica a 1002, acima do 1001 que o Pop!_OS dá ao
repositório dele. Nenhuma origem troca o BlueZ da casa num `full-upgrade`, nem
o `pop-os-release`, nem o archive, nem um PPA, mesmo com versão maior. A
forma é a expressão regular de versão: o glob `*~hefesto*` não pega a versão
que só mora no `dpkg/status`. A subida do BlueZ da casa vem pelo atualizador,
por esta receita, e só com a versão nova assinada: o `gpgv` confere o
`bluez-<versão>.tar.sign` do kernel.org contra o chaveiro
`assets/bluez-backport/chaves-de-release.asc` e as `CHAVES_DE_RELEASE` do
`BASELINE`; assinatura que não confere ou chave de fora param a peça com o
porquê. O `./uninstall.sh` tira o pino sempre, e o `--dry-run` dos
dois o lista. Para conferir: `apt-cache policy bluez` mostra `1002` na linha
`***`, e `apt full-upgrade -s` não lista o `bluez`.

Para relatar um travamento do `bluetoothd` ao BlueZ, mande o backtrace
(`coredumpctl info`), nunca o arquivo de core: ele carrega as chaves de todos os
aparelhos pareados. O core nunca sai da máquina.

O estudo que levou a este BlueZ está em
docs/history.
