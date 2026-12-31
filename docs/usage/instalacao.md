# Instalação

Os requisitos, as opções do instalador, o que ele muda no sistema e como
desfazer; o caminho curto está no [`README.md`](../../README.md).

## Requisitos

- Linux com `systemd-logind` ativo. Distribuições sem ele (Alpine com OpenRC,
  Void, Artix) não são suportadas.
- Python 3.10 ou mais novo.
- Bibliotecas do sistema: `libhidapi-hidraw0`, `libhidapi-dev`, `libudev-dev` e
  `libxi-dev`. O instalador as instala pelo gerenciador de pacotes (apt, dnf,
  pacman ou, no openSUSE Tumbleweed, zypper). Nas outras distribuições ele lista
  o que falta, e você instala pelo gerenciador da sua.
- Para os módulos de kernel: `dkms`, as ferramentas de compilação e os headers
  do kernel em uso. Se faltarem, o instalador pergunta antes de instalá-los. Sem
  eles o produto funciona com os drivers de fábrica, só sem as correções.
- Teclado na tela: `wvkbd` no Wayland, `onboard` no X11. O instalador instala o
  certo para a sua sessão; é ele que o L3 abre no modo Navegação.
- No GNOME, uma extensão de indicadores para o ícone da bandeja
  (`ubuntu-appindicators@ubuntu.com` ou `appindicatorsupport@rgcjonas.gmail.com`).

As versões conferidas de cada peça estão em [versoes-validadas.md](versoes-validadas.md).

## Do código-fonte

A versão corrente é a alfa **0.9.6.0**. Instale pela versão publicada mais nova,
que é a que as fotos e as páginas descrevem:

```bash
git clone https://github.com/Hefesto-Team/hefesto-dualsense4unix.git
cd hefesto-dualsense4unix
git checkout -B dev "$(git for-each-ref --sort=-creatordate \
  --format='%(if)%(contents:signature)%(then)%(refname:strip=2)%(end)' \
  'refs/tags/v[0-9]*' | grep -m 1 .)"
./install.sh
```

O `git checkout` põe o clone na versão publicada mais nova (a tag assinada
mais recente). Sem ele, o clone nasce na ponta do `dev`, com as novidades do dia
ainda sem publicação.

A pasta do clone é o Hefesto instalado: não a apague nem a mova depois do
`./install.sh`. O programa, a `.venv` e o desinstalador moram nessa pasta.

Sem opções, o instalador pergunta o formato (Enter escolhe o nativo), pede a
senha de administrador uma vez e pergunta antes de cada passo opcional. Enter
aceita a resposta padrão em todas. Não rode com `sudo` na frente: o `HOME`
passaria a ser o do root.

No fim, o instalador para o serviço que estava rodando, que sai na hora, e só
termina com o novo no ar. Se o serviço não voltar em 90 segundos, ele avisa e
aponta o diário (`journalctl --user -u hefesto-dualsense4unix.service -n 50`), e
o `hefesto-dualsense4unix doctor` passa a dar `[FAIL]` ao serviço habilitado e
parado.

| Opção | Efeito |
|---|---|
| `--yes`, `-y` | responde sim a tudo e usa o formato nativo (sem terminal interativo, use esta) |
| `--dry-run`, `-n` | mostra cada mudança que faria e não escreve nada |
| `--format=native\|flatpak\|deb` | pula a pergunta do formato |
| `--no-udev` | pula as regras udev e os passos que escrevem em `/etc`, menos os dos módulos de kernel |
| `--no-dkms` | não instala os módulos de kernel, nem os arquivos de `modprobe.d` que os configuram (`hefesto-hid-nintendo.conf` e `hefesto-hid-playstation.conf`) |
| `--no-systemd` | não instala o serviço |
| `--no-snd-quirk` | não grava a correção do áudio USB do controle |
| `--no-proton-pin` | não fixa a versão do Proton dos jogos e não apaga as versões antigas dele (o padrão apaga de vez as que o Hefesto extraiu e nenhum jogo usa) |
| `--keep-steam-input` | mantém o Steam Input ligado (o padrão é desligá-lo) |
| `--no-kernel-watch` | não instala a vigia do diário do kernel |
| `--force-xwayland` | abre a janela pelo XWayland |
| `--dev` | traz também as ferramentas de desenvolvimento (ruff, mypy, pytest); sem a flag, o ambiente vem só com o que o produto usa |

`./install.sh --help` mostra a lista completa.

Com o Secure Boot ligado, os módulos de kernel só carregam depois de você
inscrever a chave do DKMS e reiniciar. O instalador diz qual chave inscrever:
`/var/lib/shim-signed/mok/MOK.der` no Ubuntu, no Pop!_OS e no Linux Mint, e
`/var/lib/dkms/mok.pub` nas outras distribuições.

### Linux Mint

O Mint usa o apt e os pacotes do Ubuntu em que se baseia: o `./install.sh` roda
como no Ubuntu, sem passo a mais. No Cinnamon, quem mostra o ícone da bandeja é o
`xapp-sn-watcher`, que vem de fábrica; se o ícone não aparecer, o `doctor` diz
como ligá-lo. Na sessão X11, a de fábrica, o teclado na tela do L3 é o `onboard`.

### Arch e derivadas (CachyOS, EndeavourOS, Manjaro)

Os cabeçalhos do kernel têm de ser os do kernel que roda, e cada derivada tem o
seu (`linux-cachyos-headers`, `linux-zen-headers`, `linux612-headers`). Atualize,
reinicie se o kernel mudou e instale antes do `./install.sh`:

```bash
sudo pacman -Syu
sudo pacman -S --needed git base-devel dkms dmidecode alsa-utils \
    "$(pacman -Qqo /usr/lib/modules/$(uname -r)/vmlinuz)-headers"
```

O `wvkbd` e o `wlrctl` moram no AUR (`paru -S wvkbd`); sem o `wvkbd`, o L3 avisa
na tela em vez de abrir o teclado, e o install e o `doctor` dão o comando do
AUR (o do `paru` ou do `yay` que estiver na máquina).

No GNOME do Arch, o ícone da bandeja pede o pacote `gnome-shell-extension-appindicator`
(a extensão `appindicatorsupport@rgcjonas.gmail.com`); o install liga a extensão já
instalada e, quando falta, dá o comando do pacman. No KDE a bandeja funciona sem extensão.

Os comandos do Hefesto (`hefesto-dualsense4unix-gui`, `hefesto-chave`) ficam em
`~/.local/bin`. No Arch essa pasta não entra no `PATH` de fábrica: acrescente-a ao
`PATH`, ou abra o Hefesto pelo menu de aplicativos. No Debian, no Ubuntu e
derivados a pasta entra no login seguinte quando foi o instalador que a criou:
saia e entre na sessão. Nos dois casos, quando a pasta não está no `PATH` o fim da
instalação mostra o caminho completo do comando e diz isso.

## O que o instalador muda no sistema

| Caminho | O que é |
|---|---|
| `/etc/udev/rules.d/` | as regras dos controles, do touchpad, do giroscópio, da energia do USB (a dos adaptadores Bluetooth vale em todo computador; a dos hosts, só em computador sem bateria) e da cópia dos pareamentos. A regra do nó do DualSense físico vai fechada, e o broker o abre sob pedido; `--no-fechar-o-no` a deixa aberta. `--no-udev` pula as regras |
| `/etc/modules-load.d/hefesto-dualsense4unix.conf` | carrega `uinput` e `uhid` no boot. `--no-udev` pula |
| `/etc/modprobe.d/` | a correção do áudio USB do controle, o adaptador Bluetooth sem suspensão (com ou sem bateria) e os parâmetros dos módulos (`hefesto-hid-nintendo.conf`, `hefesto-hid-playstation.conf`). `--no-udev` pula os dois primeiros, e `--no-dkms`, os dos módulos |
| `/etc/bluetooth/main.conf.d/` e `/etc/bluetooth/main.conf` | conexão rápida e novo pareamento no BlueZ; o `main.conf` é normalizado, com cópia ao lado, e o `bluetoothd` não reinicia. `--no-udev` pula |
| `/etc/systemd/system/` | o serviço que entrega o controle físico ao Hefesto, o agente de pareamento, dois timers do Bluetooth e um ajuste do `bluetooth.service` (`/etc/systemd/system/bluetooth.service.d/10-hefesto-resilience.conf`), e tira o `/etc/systemd/system/hefesto-bt-health-watchdog.service.d/10-hefesto-maquina.conf` que uma instalação anterior deixou; com o adaptador Wi-Fi USB que o módulo `hefesto-rtw88-usb` cura, o vigia dele (`hefesto-wifi-usb-vigia.service` e `.timer`, que `--no-wifi-usb` pula). `--no-udev` pula a linha inteira |
| `~/.config/systemd/user/` | as suas unidades, que ficam rodando: o serviço (`hefesto-dualsense4unix.service`), a vigia do USB (`hefesto-dualsense4unix-storm-watch.service`) e o vigia do Steam Input (`hefesto-steam-input-guard.path`, `hefesto-steam-input-guard.timer` e `hefesto-steam-input-guard.service`). A que abre a janela no início da sessão (`hefesto-dualsense4unix-gui-hotplug.service`) só entra se você aceitar |
| `/usr/local/lib/hefesto-dualsense4unix/` | o programa desse serviço, os scripts de manutenção do Bluetooth e os três programas que as regras de administrador sem senha chamam (a ponte do Bluetooth, a placa de vídeo acordada e o atualizador). `--no-udev` pula |
| `/etc/sudoers.d/` | três regras de administrador sem senha, só gravadas depois de o `visudo -c` aprová-las: `49-hefesto-bt-ponte` (mover um controle entre adaptadores Bluetooth), `49-hefesto-placa` (a placa de vídeo acordada no jogo) e `49-hefesto-atualizador` (instalar pacote do sistema, refazer um módulo DKMS e voltar o kernel pela janela). A da ponte vale para o grupo `hefesto`; as outras duas, para a sua conta. `--sem-sudo-sem-senha` não as grava, e as três coisas ficam para o terminal; `--no-udev` também as pula, e o `./uninstall.sh` as remove |
| o grupo `hefesto` | o instalador cria o grupo e põe a sua conta nele; o grupo abre a trava do rádio, o diário do rádio e a regra da ponte. `/dev/uhid` e `/dev/uinput` não são do grupo: abrem só para quem está na frente do computador, e a conta que ficou atrás na troca de usuário não cria controle nem teclado virtual. O desinstalador tira a conta e apaga o grupo. `--no-udev` pula |
| `/etc/tmpfiles.d/` | `hefesto-dualsense4unix-radio.conf` cria `/run/hefesto-dualsense4unix/` e a trava do rádio dividida pelos serviços (`--no-udev` pula); o modo desempenho acrescenta os `hefesto-desempenho-*.conf` |
| `/etc/NetworkManager/` | com um adaptador Wi-Fi USB Realtek, o dispatcher `/etc/NetworkManager/dispatcher.d/90-hefesto-wifi-usb` tira o scan de fundo a cada associação (`--no-wifi-usb` pula), e, em computador sem bateria, um arquivo em `/etc/NetworkManager/conf.d/` com `wifi.powersave=2` desliga a economia de energia dele, sem reconectar a rede |
| o modo desempenho | `hefesto-desempenho.service` em `/etc/systemd/system/`, que põe o perfil de energia em Performance a cada boot, mais os `hefesto-desempenho-*.conf` em `/etc/modprobe.d/` e `/etc/tmpfiles.d/`. Vale em todo computador, notebook ou de mesa, sem pergunta; `--sem-desempenho` recusa. O desinstalador desfaz |
| `/usr/share/alsa/ucm2/USB-Audio/Hefesto/` e `/usr/share/alsa/ucm2/conf.d/USB-Audio/` | o verbo HiFi do DualSense, sem tocar o pacote `alsa-ucm-conf` (`--no-ucm` pula) |
| `/etc/apt/preferences.d/`, `/etc/apt/keyrings/` e `/var/lib/hefesto-pipewire/` | só no Pop!_OS 24.04, e só com `dpkg`: o PipeWire e o WirePlumber corrigidos. O instalador constrói os pacotes em `~/.cache/hefesto-dualsense4unix/`, publica-os como uma fonte do apt própria (`/var/lib/hefesto-pipewire/`, assinada por `/etc/apt/keyrings/hefesto-pipewire.gpg`), fixa a prioridade em `/etc/apt/preferences.d/hefesto-pipewire`, troca os pacotes que a máquina já tem e **reinicia o som da sessão**: os controles perdem o som e o microfone por alguns segundos. Com a Steam aberta o passo recusa. `--no-udev` pula, e o `--dry-run` mostra cada passo. O BlueZ corrigido, quando você o instala, fica fixado do mesmo jeito em `/etc/apt/preferences.d/hefesto-bluez`, e o portal de captura do COSMIC (só com `--com-tela`) em `/etc/apt/preferences.d/hefesto-portal-cosmic` |
| `/var/lib/hefesto-dualsense4unix/bt-bonds/` | cópias de segurança dos pareamentos Bluetooth. `--no-udev` pula |
| cmdline do kernel | `usbcore.autosuspend=-1` (só em computador sem bateria), pelo kernelstub, pelo grub ou pelo `/etc/kernel/cmdline`. Mais `usbcore.quirks=054c:0ce6:gn` (o DualSense, com ou sem bateria), na linha de partida e, já neste boot, no sysfs: cura o `-71` do controle pelo cabo e custa uns segundos quando ele chega. Uma entrada de outro dono no mesmo token é preservada, e o desinstalador tira só o que o Hefesto pôs |
| módulos de kernel (DKMS) | `hefesto-hid-playstation`, `hefesto-hid-nintendo`, `hefesto-rtw88-usb` e `hefesto-usb-f-hid`. Eles não apagam os módulos de fábrica e valem a partir do próximo boot. O `hefesto-usb-f-hid` (a resposta dos controles virtuais ao jogo no Proton) troca na hora quando nenhum outro aparelho o usa. `--no-dkms` pula |
| teclado na tela | `wvkbd` ou `onboard`, pelo gerenciador de pacotes. `--no-osk` pula |
| a Steam | desliga o Steam Input, põe o Hefesto nas Opções de Inicialização dos jogos e fixa o Proton, sempre com cópia de segurança dos arquivos da Steam; as versões do Proton que o Hefesto extraiu e nenhum jogo usa saem de vez, sem cópia e só com a Steam e os jogos fechados (`--no-proton-pin` evita, e `--dry-run` lista as pastas que sairiam) |

O `hefesto-rtw88-usb` corrige um adaptador Wi-Fi USB (RTL8822BU) que derrubava
o Bluetooth do controle. Sem um adaptador desses ligado na máquina, o instalador pula o módulo e o vigia do Wi-Fi USB, e diz por quê; ao plugar um, rode `./install.sh` de novo.

### O vigia do Steam Input

O Steam Input não é desligado uma vez só: o vigia volta a desligá-lo e repõe o
Hefesto nas Opções de Inicialização. Ele acorda quando a Steam grava em
`userdata/` (o `.path`) e a cada 30 minutos (o `.timer`). Com a Steam aberta ele
espera. Se o vigia parar, a aba Sistema avisa.

Para desligar só o vigia:

```bash
systemctl --user disable --now hefesto-steam-input-guard.path hefesto-steam-input-guard.timer
```

### O Bluetooth

Quatro ajustes entram por padrão:

- **O BlueZ corrigido** (a versão está em `assets/bluez-backport/BASELINE`). O
  BlueZ 5.72 do Ubuntu 24.04 trava com vários
  controles e pode perder pareamentos. O instalador só instala o BlueZ corrigido
  se os pacotes já estiverem em `~/.cache/hefesto-dualsense4unix/bluez-backport/`;
  a receita está em [receita-backport-bluez.md](receita-backport-bluez.md). Depois
  da troca, pareie os controles de novo uma vez.
- **O agente de pareamento** (`bt-agent`, do pacote `bluez-tools`) responde aos
  pedidos do BlueZ. Sem ele o pareamento pode ficar pela metade.
- **Dois timers:** `hefesto-bt-bonds-snapshot.timer` copia os pareamentos a cada
  15 minutos, e `hefesto-bt-health-watchdog.timer` reinicia o Bluetooth quando
  ele trava.
- **A cópia dos pareamentos** em `/var/lib/hefesto-dualsense4unix/bt-bonds/`,
  tirada pelo timer e a cada conexão. Na pasta do clone,
  `scripts/bt_bonds_restore.sh` a devolve; os pacotes não o trazem.

## Atualizar

Instalado pelo código (clone no ramo `dev`, árvore limpa, sem jogo aberto), o
Hefesto baixa a versão publicada mais nova quando a janela abre (a tag assinada
do projeto; a que ainda não tem a assinatura fica de fora, e a assinada mais
velha vale), e só a aceita se cada commit novo vier assinado por uma chave da
lista do projeto
(`assets/assinaturas/quem-assina`; a troca de chave está em
[troca-da-chave.md](troca-da-chave.md)). Com a **Atualização automática** ligada na
aba Sistema, a versão baixada entra ao fechar a janela, 14 dias depois de
publicada, e o `install.sh` roda fora da janela quando a mudança pede. Desligada, que é o padrão, nada entra
sozinho: a versão nova aparece na linha do Hefesto em **Atualizações** e espera o
clique em **Atualizar tudo**. Para desligar, tire a marca de **Atualização
automática**. O canal padrão é o das versões publicadas; para receber as
novidades antes da publicação, rode no clone
`.venv/bin/python -m hefesto_dualsense4unix.app.actions.atualizador --canal dev`
(`--canal publicado` volta); a novidade do `dev` não tem data de publicação e
espera sempre o **Atualizar tudo**. No canal das versões publicadas, a linha do Hefesto
em **Atualizações** volta à versão de antes, com a cópia da configuração; no do
`dev`, o próximo avanço a desfaria, e o voltar não se oferece. Os pacotes `.deb`, Flatpak e AppImage não sobem sozinhos: a linha
do Hefesto mostra a versão nova e como instalá-la.

## Pacotes

Cada versão publicada traz os pacotes prontos na página de releases:
<https://github.com/Hefesto-Team/hefesto-dualsense4unix/releases>. O caminho testado com
controles segue sendo o `./install.sh`; o pacote é o atalho de quem não quer clonar o código.

| Arquivo | Para quem | Como atualizar |
|---|---|---|
| `*.deb` | Ubuntu 22.04, 24.04 e 26.04, Debian 12 e 13 e as derivadas: há um por distribuição, construído e instalado na imagem limpa da própria distribuição, e o nome do arquivo diz qual (`hefesto-dualsense4unix_<versão>_amd64_py313_debian13.deb`); baixe o da sua, porque o `apt` recusa o de outro Python | baixe o novo e abra no instalador do sistema (`sudo apt install ./arquivo.deb`) |
| `*.flatpak` | quem usa Flatpak; o bundle traz o que o Hefesto precisa dentro | baixe o novo e rode o mesmo `flatpak install --user arquivo.flatpak`; o `flatpak update` não busca o Hefesto, que não está no Flathub |
| `*.AppImage` | qualquer distribuição x86\_64; só a linha de comando, sem a janela | baixe o novo, dê permissão de execução e rode no terminal |
| `*.whl` | quem quer o pacote Python num ambiente próprio | `pip install -U ./arquivo.whl` |
| `*.tar.gz` | o código-fonte da versão, para quem empacota | baixe o novo |
| `xgameruntime.dll` e `gameinput.dll` | ninguém: são as peças dos jogos do Xbox para PC (GDK) no Wine e no Proton, que o instalador busca sozinho | nada a fazer; quando a peça muda, a linha **GameInput** de **Atualizações** espera o **Atualizar tudo** |
| `sonda-gdk.exe` e `sonda-gameinput.exe` | ninguém: programas de prova das duas peças, que conferem a versão | nada a fazer |
| `LICENCA-DA-ORIGEM.txt` | o aviso de licença das duas peças | nada a fazer |
| `FONTES-DE-TERCEIROS.txt` | a licença e o endereço do fonte de cada peça de terceiros que vai nos pacotes | nada a fazer |

O `SHA256SUMS` fica ao lado, com a soma de cada arquivo. Fora dos arquivos da release, o
**Arch** tem o `PKGBUILD` no artefato `pacotes-<versão>` da execução da release (baixe-o e rode
`makepkg -si`; para atualizar, baixe o da versão nova e rode de novo) e o **Nix**, o `flake.nix`
da raiz (`nix flake update` para subir). O AUR ainda não tem o pacote.

### Conferir o que você baixou

Baixe o `SHA256SUMS` junto com o arquivo e rode, na mesma pasta:

```bash
sha256sum -c SHA256SUMS --ignore-missing
```

Cada arquivo também traz um atestado de procedência, que diz de qual commit e de qual fluxo ele saiu:

```bash
gh attestation verify NOME-DO-ARQUIVO --repo Hefesto-Team/hefesto-dualsense4unix
```

### O que o pacote não faz

- Nenhum pacote faz os ajustes de sistema do `./install.sh`: a correção do BlueZ e do PipeWire, o
  Steam Input, os parâmetros de boot, as regras de administrador sem senha e o grupo `hefesto`.
- O `.deb` põe o programa, as regras udev e o serviço que entrega o controle físico, e compila os
  módulos de kernel quando o `dkms` e os cabeçalhos do kernel em uso estão no sistema; sem eles,
  o controle segue com os drivers de fábrica.
- O Flatpak não grava no sistema: as regras udev e os módulos de kernel vêm do ajudante que
  [flatpak.md](flatpak.md) descreve.
- O AppImage não grava nada no sistema e não abre a janela.

### Construir o pacote

Na pasta do clone:

- **`.deb`**: `scripts/build_deb.sh`. O pacote leva o ambiente Python dele, com o
  `pydantic` 2 dentro: não há o que instalar antes.
- **Flatpak**: `scripts/build_flatpak.sh`; ver [flatpak.md](flatpak.md), que traz o comando do sistema que libera o controle e o que o desfaz (`--remover`).
- **AppImage**: `scripts/build_appimage.sh`, o da release, só com a linha de comando. O instalador não oferece AppImage com janela; o formato portátil com janela é o Flatpak.
- **Arch**: `packaging/arch/PKGBUILD`. **Fedora**: `packaging/fedora/hefesto-dualsense4unix.spec`.
  **Nix**: `packaging/nix/package.nix`, pelo `flake.nix` da raiz.

## Reaplicar as regras udev

Depois de trocar de kernel ou perder a permissão do controle:

```bash
sudo bash scripts/install_udev.sh                                        # na pasta do clone (./install.sh)
sudo bash /usr/share/hefesto-dualsense4unix/scripts/install-host-udev.sh # .deb
sudo bash "$(flatpak info --show-location io.github.hefesto_team.hefesto_dualsense4unix)/files/bin/install-host-udev.sh" # Flatpak, fora do sandbox
```

Desconecte e reconecte o controle. `ls -l /dev/uinput /dev/uhid` e o pad
virtual que o Hefesto cria devem mostrar um `+` (a permissão da sessão). O
`hidraw` do DualSense físico, não: com a regra do nó fechada, que é o padrão, ele
nasce só do root e o broker o abre sob pedido, e é assim que deve estar. Quem
confere isso é o `hefesto-dualsense4unix doctor`.

## Desinstalar

```bash
./uninstall.sh
```

De qualquer pasta, `hefesto-desinstalar` faz o mesmo (o instalador o grava ao lado
dos outros comandos). Se a pasta do clone foi apagada, ele diz isso e como
desfazer: clone o Hefesto de novo em qualquer pasta e rode `./uninstall.sh` de lá.

Desfaz o que o instalador fez: serviços, regras udev, arquivos de `modprobe.d` e
do BlueZ, timers, módulos de kernel, os parâmetros de boot que o Hefesto pôs e
as Opções de Inicialização da Steam. O Steam Input volta a como estava antes do
Hefesto, pela cópia que o primeiro instalador guardou ao lado de cada
`localconfig.vdf` (sem cópia, fica como está; `--keep-steam-input` não o toca).

Ficam, por padrão: a sua configuração, as cópias de pareamento do Bluetooth e o
BlueZ corrigido (`--restore-bluez` devolve o da distribuição).

Cada desinstalação guarda as cópias de pareamento numa pasta com a data,
`/var/lib/hefesto-dualsense4unix/bt-bonds.pre-uninstall-<data>`, e diz como
restaurá-las. `--purge-config` apaga a configuração (depois de uma cópia de
segurança) e todas essas cópias, inclusive as de uninstalls anteriores.
`--dry-run` mostra o que sairia, sem tirar nada.

Para limpar instalações antigas de outros formatos, na pasta do clone (instalação pelo `./install.sh`):

```bash
bash scripts/purge.sh --dry-run
bash scripts/purge.sh --yes
```

## Onde foi testado

| Distribuição | Sessão | Estado |
|---|---|---|
| Pop!\_OS 24.04 | COSMIC | testado com controles |
| Ubuntu 22.04 e 24.04 | GNOME | integração contínua, sem controle |
| Debian 12 | qualquer | sem controle; no kernel 6.1 o `hid-playstation`, o `hid-nintendo` e o `usb_f_hid` ficam nos de fábrica, e o `doctor` diz o motivo |
| Arch e CachyOS | contêiner | o ensaio e o install terminam, sem controle, e todo pacote que o install pede existe no repositório oficial (medido em 30/11/2026); no CachyOS o `hid-playstation` e o `hid-nintendo` ficam nos de fábrica (o kernel dele muda o `hid-ids.h`), e o `usb_f_hid` compila |
| Linux Mint 22 | contêiner | o ensaio e o install terminam, sem controle, e todo pacote que o install pede existe no repositório do Mint (medido em 30/11/2026) |
| openSUSE Tumbleweed | contêiner | contêiner, sem controle: os nomes de pacote do zypper medidos em 05/12/2026; o Leap e o SLES ainda não |
| Fedora, Debian 13 | qualquer | não testado; relatos são bem-vindos |
