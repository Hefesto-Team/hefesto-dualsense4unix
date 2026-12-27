<div align="center">

<img src="assets/appimage/Hefesto-Dualsense4Unix.png" width="120" alt="Logo do Hefesto">

# Hefesto - DualSense4Unix

O DualSense completo no Linux: gatilhos adaptativos, luz, vibração, giroscópio, áudio e até quatro jogadores.

[![Versão: 0.9.6.0 alfa](https://img.shields.io/badge/vers%C3%A3o-0.9.6.0%20alfa-6a3fb4.svg)](https://github.com/Hefesto-Team/hefesto-dualsense4unix/releases/latest)
[![Licença GPL-3.0-or-later](https://img.shields.io/badge/licen%C3%A7a-GPL--3.0--or--later-blue.svg)](LICENSE)
[![Plataforma Linux](https://img.shields.io/badge/plataforma-Linux-informational.svg)](docs/usage/versoes-validadas.md)

</div>

## <img src="docs/usage/assets/glifos/hefesto.svg" height="26" alt="">O que é

Um serviço que faz o DualSense, do PS5, funcionar por inteiro no Linux, pelo cabo ou pelo Bluetooth. Cada controle
vira um jogador, até quatro, e tudo se ajusta numa janela.

- <img src="docs/usage/assets/glifos/l2.svg" height="18" alt="">Gatilhos adaptativos, barra de luz, luz de jogador e vibração, por controle.
- <img src="docs/usage/assets/glifos/giroscopio.svg" height="18" alt="">Giroscópio, touchpad, microfone e alto-falante chegam ao jogo.
- <img src="docs/usage/assets/glifos/circle.svg" height="18" alt="">O jogo pode ver um DualSense, um Xbox 360 ou um Nintendo Pro.
- <img src="docs/usage/assets/glifos/cross.svg" height="18" alt="">Botão trocado, mira pelo giroscópio e o controle como mouse e teclado.
- <img src="docs/usage/assets/glifos/dpad_right.svg" height="18" alt="">Perfis por jogo para Steam, Heroic e Flatpak, que entram sozinhos quando o jogo abre.

| Jogar | Gatilhos | Iluminação |
|---|---|---|
| ![Jogar](docs/usage/assets/aba-01-jogar.png) | ![Gatilhos](docs/usage/assets/aba-03-gatilhos.png) | ![Iluminação](docs/usage/assets/aba-04-iluminacao.png) |
| **Vibração** | **Navegação** | **Conexões** |
| ![Vibração](docs/usage/assets/aba-05-vibracao.png) | ![Navegação](docs/usage/assets/aba-06-navegacao.png) | ![Conexões](docs/usage/assets/aba-08-conexoes.png) |
| **Sistema** | **Perfis** | **Experimental** |
| ![Sistema](docs/usage/assets/aba-09-sistema.png) | ![Perfis](docs/usage/assets/aba-10-perfis.png) | ![Experimental](docs/usage/assets/aba-07-lancadores.png) |

[As nove abas, uma a uma](docs/usage/abas.md).

## <img src="docs/usage/assets/glifos/dpad_down.svg" height="26" alt="">Instalar

Você precisa de Linux com systemd, Python 3.10 ou mais novo e um DualSense ou DualSense Edge.

```bash
git clone https://github.com/Hefesto-Team/hefesto-dualsense4unix.git
cd hefesto-dualsense4unix
git checkout -B dev "$(git for-each-ref --sort=-creatordate \
  --format='%(if)%(contents:signature)%(then)%(refname:strip=2)%(end)' \
  'refs/tags/v[0-9]*' | grep -m 1 .)"
./install.sh
```

- Não rode com `sudo` na frente: o instalador pede a senha uma vez.
- Vem sem garantia e mexe no kernel, no som e no `sudo`: `./install.sh --dry-run` mostra o plano, `./uninstall.sh` desfaz.
- Os pacotes prontos (`.deb`, Flatpak e AppImage) saem em cada
  [versão publicada](https://github.com/Hefesto-Team/hefesto-dualsense4unix/releases).

O que o instalador muda no sistema, as atualizações e como desinstalar estão no
[guia de instalação](docs/usage/instalacao.md); o que ele lê e guarda, em [Privacidade](docs/usage/privacidade.md).

## <img src="docs/usage/assets/glifos/touchpad.svg" height="26" alt="">Usar

1. Abra o Hefesto pelo menu de aplicativos.
2. Na aba Conexões, ligue o Procurar e segure PS + Create no controle.
3. Clique em Parear na linha dele.

Na aba Jogar, o Modo escolhe como o controle chega ao jogo. O resto está no [guia de uso](docs/usage/modos.md) e na
[documentação](https://hefesto-team.github.io/hefesto-dualsense4unix/wiki/Home/).

## <img src="docs/usage/assets/glifos/edge_traseira.svg" height="26" alt="">Extensões

Uma extensão traz o que nem todo mundo usa e se instala na aba Experimental ou com
`hefesto-dualsense4unix mod instalar <endereço>`; o contrato está na
[porta das modificações](docs/protocol/porta-das-modificacoes.md). O instalador traz o Modo imersão e o Gerenciador
de tema, e a que você remover não volta.

| extensão | o que traz |
| --- | --- |
| [hefesto-mod-imersao](https://github.com/Hefesto-Team/hefesto-mod-imersao) | o controle reage ao jogo com som, vibração, luz e gatilhos |
| [hefesto-mod-tema](https://github.com/Hefesto-Team/hefesto-mod-tema) | o Gerenciador de tema da janela |

## <img src="docs/usage/assets/glifos/bateria.svg" height="26" alt="">Limitações

- Versão alfa, testada com controle no Pop!_OS 24.04 com COSMIC
  ([versões validadas](docs/usage/versoes-validadas.md)).
- Sem `systemd-logind` (Alpine, Void, Artix), não funciona.
- No GNOME e no KDE, o perfil não troca sozinho com jogo em janela Wayland nativa.

Quando algo falhar, rode `hefesto-dualsense4unix doctor` e veja o [guia de problemas](docs/usage/troubleshooting.md).

## <img src="docs/usage/assets/glifos/options.svg" height="26" alt="">As dez regras

O porquê está em [As dez regras do Hefesto](docs/REGRAS.md).

1. Cure na origem
2. Decida para todo controle, toda conexão e todo modo
3. Faça o aparelho obedecer à tela
4. Ponha e tire do sistema só pelo instalador
5. Ensine o sistema em vez de brigar com ele
6. Sirva a qualquer pessoa em qualquer PC
7. Mantenha uma fonte só
8. Faça o teste morder
9. Não pese o PC de quem usa
10. Encolha sem perder função

## <img src="docs/usage/assets/glifos/mic.svg" height="26" alt="">Contribuir

Issues são bem-vindas, com a saída de `hefesto-dualsense4unix doctor --para-colar`. Para mexer no código, abra uma
issue antes e leia o [guia](.github/CONTRIBUTING.md#onde-está-cada-coisa) e o
[das ferramentas](.github/ROTEIRO.md), em pt-BR.
[Quem contribuiu](docs/CONTRIBUIDORES.md).

Se o Hefesto te ajuda, considere apoiar pelo [Patreon](https://www.patreon.com/Hefesto_Team): é doação, sem contrapartida.

## <img src="docs/usage/assets/glifos/stick_r.svg" height="26" alt="">Quem faz

Feito por [Vitória Maria](https://github.com/vitoriamariadb), [André Farias](https://github.com/AndreBFarias),
[Johnathan](https://github.com/Haktakai) e [João V. Farias](https://github.com/BeyondMagic).

## <img src="docs/usage/assets/glifos/dpad_right.svg" height="26" alt="">Quem abriu o caminho

Outras pessoas fizeram antes a parte mais difícil e publicaram. Obrigado. Cada selo leva ao trabalho.

### <img src="docs/usage/assets/glifos/haptica.svg" height="22" alt="">O som, o microfone e a vibração pelo Bluetooth

[![SAxense, de Sdore](https://img.shields.io/badge/SAxense-Sdore-6a3fb4?labelColor=2b2838)](https://github.com/egormanga/SAxense)
[![DS5Dongle, de awalol](https://img.shields.io/badge/DS5Dongle-awalol-6a3fb4?labelColor=2b2838)](https://github.com/awalol/DS5Dongle)
[![dualsense-bt-haptics, de awalol](https://img.shields.io/badge/dualsense--bt--haptics-awalol-6a3fb4?labelColor=2b2838)](https://github.com/awalol/dualsense-bt-haptics)
[![Senshi, de TechAntohere](https://img.shields.io/badge/Senshi-TechAntohere-6a3fb4?labelColor=2b2838)](https://github.com/TechAntohere/Senshi)
[![dualsense-neo, de forgerpl](https://img.shields.io/badge/dualsense--neo-forgerpl-6a3fb4?labelColor=2b2838)](https://github.com/forgerpl/dualsense-neo)

### <img src="docs/usage/assets/glifos/circle.svg" height="22" alt="">A cor do plástico

[![dualshock-tools, de the_al, Mathias Malmqvist e romek77](https://img.shields.io/badge/dualshock--tools-the__al%2C%20Mathias%20Malmqvist%20e%20romek77-a8327f?labelColor=2b2838)](https://github.com/dualshock-tools/dualshock-tools.github.io)
[![dualsense-ts, de nsfm](https://img.shields.io/badge/dualsense--ts-nsfm-a8327f?labelColor=2b2838)](https://github.com/nsfm/dualsense-ts)

### <img src="docs/usage/assets/glifos/r2.svg" height="22" alt="">Os gatilhos

[![os efeitos de gatilho, de Nielk1](https://img.shields.io/badge/Os%20efeitos%20de%20gatilho-Nielk1-2f62c4?labelColor=2b2838)](https://gist.github.com/Nielk1/6d54cc2c00d2201ccb8c2720ad7538db)
[![pydualsense, de Florian K.](https://img.shields.io/badge/pydualsense-Florian%20K.-2f62c4?labelColor=2b2838)](https://github.com/flok/pydualsense)

### <img src="docs/usage/assets/glifos/stick_l.svg" height="22" alt="">O mapa do controle

[![Game Controller Collective Wiki](https://img.shields.io/badge/Game%20Controller%20Collective%20Wiki-0b7480)](https://controllers.fandom.com/wiki/Sony_DualSense/Data_Structures)
[![hid-playstation, de Sony Interactive Entertainment](https://img.shields.io/badge/hid--playstation-Sony%20Interactive%20Entertainment-0b7480?labelColor=2b2838)](https://github.com/torvalds/linux)
[![dualsensectl, de nowrep](https://img.shields.io/badge/dualsensectl-nowrep-0b7480?labelColor=2b2838)](https://github.com/nowrep/dualsensectl)
[![SDL, de Sam Lantinga](https://img.shields.io/badge/SDL-Sam%20Lantinga-0b7480?labelColor=2b2838)](https://github.com/libsdl-org/SDL)
[![dualsense, de nondebug](https://img.shields.io/badge/dualsense-nondebug-0b7480?labelColor=2b2838)](https://github.com/nondebug/dualsense)
[![DualSense-Windows, de Ohjurot](https://img.shields.io/badge/DualSense--Windows-Ohjurot-0b7480?labelColor=2b2838)](https://github.com/Ohjurot/DualSense-Windows)
[![Special K, de Kaldaien](https://img.shields.io/badge/Special%20K-Kaldaien-0b7480?labelColor=2b2838)](https://github.com/SpecialKO/SpecialK)

### <img src="docs/usage/assets/glifos/dpad_up.svg" height="22" alt="">Os controles da Nintendo e da 8BitDo

[![Nintendo_Switch_Reverse_Engineering, de dekuNukem](https://img.shields.io/badge/Nintendo__Switch__Reverse__Engineering-dekuNukem-2c7340?labelColor=2b2838)](https://github.com/dekuNukem/Nintendo_Switch_Reverse_Engineering)
[![hid-nintendo, de Daniel J. Ogorchock, Nadia Holmquist Pedersen, Emily Strickland e Ryan McClelland](https://img.shields.io/badge/hid--nintendo-Ogorchock%2C%20Pedersen%2C%20Strickland%20e%20McClelland-2c7340?labelColor=2b2838)](https://github.com/torvalds/linux)
[![8bitdo-firmware, de fwupd](https://img.shields.io/badge/8bitdo--firmware-fwupd-2c7340?labelColor=2b2838)](https://github.com/fwupd/8bitdo-firmware)
[![joycon-turnoff, de Sopsy](https://img.shields.io/badge/joycon--turnoff-Sopsy-2c7340?labelColor=2b2838)](https://github.com/Sopsy/joycon-turnoff)

### <img src="docs/usage/assets/glifos/giroscopio.svg" height="22" alt="">O movimento nos emuladores

[![cemuhook-protocol, de v1993](https://img.shields.io/badge/cemuhook--protocol-v1993-8a5a00?labelColor=2b2838)](https://github.com/v1993/cemuhook-protocol)
[![gcemuhook, de v1993](https://img.shields.io/badge/gcemuhook-v1993-8a5a00?labelColor=2b2838)](https://github.com/v1993/gcemuhook)
[![evdevhook2, de v1993](https://img.shields.io/badge/evdevhook2-v1993-8a5a00?labelColor=2b2838)](https://github.com/v1993/evdevhook2)
[![joycond-cemuhook, de joaorb64](https://img.shields.io/badge/joycond--cemuhook-joaorb64-8a5a00?labelColor=2b2838)](https://github.com/joaorb64/joycond-cemuhook)
[![DS4Windows, de Jays2Kings, Ryochan7, Schmaldeo e hbashton](https://img.shields.io/badge/DS4Windows-Jays2Kings%2C%20Ryochan7%2C%20Schmaldeo%20e%20hbashton-8a5a00?labelColor=2b2838)](https://github.com/hbashton/DS4Windows)
[![Azahar](https://img.shields.io/badge/Azahar-8a5a00)](https://github.com/azahar-emu/azahar)
[![Dolphin](https://img.shields.io/badge/Dolphin-8a5a00)](https://github.com/dolphin-emu/dolphin)
[![Cemu](https://img.shields.io/badge/Cemu-8a5a00)](https://github.com/cemu-project/Cemu)
[![shadPS4](https://img.shields.io/badge/shadPS4-8a5a00)](https://github.com/shadps4-emu/shadPS4)
[![KytyPS5](https://img.shields.io/badge/KytyPS5-8a5a00)](https://github.com/KytyPS5/KytyPS5)
[![AnyPS5, de boykopovar](https://img.shields.io/badge/AnyPS5-boykopovar-8a5a00?labelColor=2b2838)](https://github.com/boykopovar/AnyPS5)

### <img src="docs/usage/assets/glifos/alto-falante.svg" height="22" alt="">O Bluetooth, o som e a tela no Linux

[![BlueZ](https://img.shields.io/badge/BlueZ-4a4fb8)](https://github.com/bluez/bluez)
[![PipeWire](https://img.shields.io/badge/PipeWire-4a4fb8)](https://gitlab.freedesktop.org/pipewire/pipewire)
[![WirePlumber](https://img.shields.io/badge/WirePlumber-4a4fb8)](https://gitlab.freedesktop.org/pipewire/wireplumber)
[![libopus, de Xiph.Org](https://img.shields.io/badge/libopus-Xiph.Org-4a4fb8?labelColor=2b2838)](https://github.com/xiph/opus)
[![Bumble, de Google](https://img.shields.io/badge/Bumble-Google-4a4fb8?labelColor=2b2838)](https://github.com/google/bumble)
[![xdg-desktop-portal-cosmic, de System76](https://img.shields.io/badge/xdg--desktop--portal--cosmic-System76-4a4fb8?labelColor=2b2838)](https://github.com/pop-os/xdg-desktop-portal-cosmic)
[![cosmic-protocols, de System76](https://img.shields.io/badge/cosmic--protocols-System76-4a4fb8?labelColor=2b2838)](https://github.com/pop-os/cosmic-protocols)
[![os autores dos módulos do Linux](https://img.shields.io/badge/M%C3%B3dulos%20do%20Linux-quem%20os%20escreve-4a4fb8?labelColor=2b2838)](https://github.com/torvalds/linux)

### <img src="docs/usage/assets/glifos/cross.svg" height="22" alt="">Os jogos no Linux

[![Wine](https://img.shields.io/badge/Wine-8b3fa0)](https://gitlab.winehq.org/wine/wine)
[![o artigo de Nicholas Tay](https://img.shields.io/badge/O%20DualSense%20no%20Wine-Nicholas%20Tay-8b3fa0?labelColor=2b2838)](https://nick.tay.blue/2024/01/21/wine-dualsense/)
[![Proton, de Valve](https://img.shields.io/badge/Proton-Valve-8b3fa0?labelColor=2b2838)](https://github.com/ValveSoftware/Proton)
[![Proton-GE, de GloriousEggroll](https://img.shields.io/badge/Proton--GE-GloriousEggroll-8b3fa0?labelColor=2b2838)](https://github.com/GloriousEggroll/proton-ge-custom)
[![DXVK, de doitsujin](https://img.shields.io/badge/DXVK-doitsujin-8b3fa0?labelColor=2b2838)](https://github.com/doitsujin/dxvk)
[![VKD3D-Proton, de HansKristian-Work](https://img.shields.io/badge/VKD3D--Proton-HansKristian--Work-8b3fa0?labelColor=2b2838)](https://github.com/HansKristian-Work/vkd3d-proton)
[![umu-launcher, de Open Wine Components](https://img.shields.io/badge/umu--launcher-Open%20Wine%20Components-8b3fa0?labelColor=2b2838)](https://github.com/Open-Wine-Components/umu-launcher)
[![Heroic](https://img.shields.io/badge/Heroic-8b3fa0)](https://github.com/Heroic-Games-Launcher/HeroicGamesLauncher)
[![Lutris](https://img.shields.io/badge/Lutris-8b3fa0)](https://github.com/lutris/lutris)
[![MangoHud, de flightlessmango](https://img.shields.io/badge/MangoHud-flightlessmango-8b3fa0?labelColor=2b2838)](https://github.com/flightlessmango/MangoHud)

### <img src="docs/usage/assets/glifos/triangle.svg" height="22" alt="">O controle dentro de cada jogo

[![Steam Input, de Valve](https://img.shields.io/badge/Steam%20Input-Valve-2e6b92?labelColor=2b2838)](https://partner.steamgames.com/doc/api/isteaminput)
[![dualsense-games-compat-check, de ClearlyClaire](https://img.shields.io/badge/dualsense--games--compat--check-ClearlyClaire-2e6b92?labelColor=2b2838)](https://github.com/ClearlyClaire/dualsense-games-compat-check)
[![forza-data-web, de geeooff](https://img.shields.io/badge/forza--data--web-geeooff-2e6b92?labelColor=2b2838)](https://github.com/geeooff/forza-data-web)
[![forza_motorsport, de nettrom](https://img.shields.io/badge/forza__motorsport-nettrom-2e6b92?labelColor=2b2838)](https://github.com/nettrom/forza_motorsport)
[![HorizonHaptics, de haritha99ch](https://img.shields.io/badge/HorizonHaptics-haritha99ch-2e6b92?labelColor=2b2838)](https://github.com/haritha99ch/HorizonHaptics)
[![AreWeAntiCheatYet, de Starz0r e Curve](https://img.shields.io/badge/AreWeAntiCheatYet-Starz0r%20e%20Curve-2e6b92?labelColor=2b2838)](https://github.com/AreWeAntiCheatYet/AreWeAntiCheatYet)
[![steam-for-linux](https://img.shields.io/badge/steam--for--linux-quem%20relata%20e%20responde-2e6b92?labelColor=2b2838)](https://github.com/ValveSoftware/steam-for-linux)

### <img src="docs/usage/assets/glifos/share.svg" height="22" alt="">Quem veio antes deles

[![Chiaki, de thestr4ng3r](https://img.shields.io/badge/Chiaki-thestr4ng3r-5c5a78?labelColor=2b2838)](https://git.sr.ht/~thestr4ng3r/chiaki)
[![chiaki-ng, de streetpea](https://img.shields.io/badge/chiaki--ng-streetpea-5c5a78?labelColor=2b2838)](https://github.com/chiaki-ng/chiaki-ng)
[![dualsense-tester, de daidr](https://img.shields.io/badge/dualsense--tester-daidr-5c5a78?labelColor=2b2838)](https://github.com/daidr/dualsense-tester)
[![node-dualsense, de CamTosh](https://img.shields.io/badge/node--dualsense-CamTosh-5c5a78?labelColor=2b2838)](https://github.com/CamTosh/node-dualsense)
[![Pico_W-Dualsense, de rafaelvaloto](https://img.shields.io/badge/Pico__W--Dualsense-rafaelvaloto-5c5a78?labelColor=2b2838)](https://github.com/rafaelvaloto/Pico_W-Dualsense)
[![ViGEmBus, de nefarius](https://img.shields.io/badge/ViGEmBus-nefarius-5c5a78?labelColor=2b2838)](https://github.com/nefarius/ViGEmBus)

Eles também agradecem a dogtopus, Battle Beaver Customs, Peter Rankin, FrotBot, MTCKC e Davidobot.

O que cada um ensinou ao Hefesto, com a licença de cada projeto, está no [NOTICE](NOTICE).

## <img src="docs/usage/assets/glifos/square.svg" height="26" alt="">Licença

GPL-3.0-or-later; os módulos de kernel em `assets/dkms/` seguem a licença do Linux, e as versões até a 0.9.5.1 saíram
sob MIT. Detalhes em [LICENSE](LICENSE) e [NOTICE](NOTICE).

## <img src="docs/usage/assets/glifos/l1.svg" height="26" alt="">Marcas

O Hefesto é um projeto independente. DualSense, PlayStation, Xbox, Nintendo Switch e Steam são marcas de Sony,
Microsoft, Nintendo e Valve, que não patrocinam, aprovam nem mantêm este projeto.
