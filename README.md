<div align="center">

<img src="assets/appimage/Hefesto-Dualsense4Unix.png" width="120" alt="Logo do Hefesto">

# Hefesto - DualSense4Unix

O DualSense completo no Linux: gatilhos adaptativos, luz, vibração, giroscópio, áudio e até quatro jogadores.

[![Licença](https://img.shields.io/badge/licen%C3%A7a-GPL--3.0--or--later%20%2B%20GPL--2.0-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10+-green.svg)](https://www.python.org/)
[![Versão](https://img.shields.io/badge/vers%C3%A3o-0.9.5.9%20alfa-6a3fb4.svg)](CHANGELOG.md)
[![CI](https://github.com/Hefesto-Team/hefesto-dualsense4unix/actions/workflows/ci.yml/badge.svg?event=push)](https://github.com/Hefesto-Team/hefesto-dualsense4unix/actions/workflows/ci.yml)
[![Patreon](https://img.shields.io/badge/Patreon-apoiar-f96854.svg?logo=patreon&logoColor=white)](https://www.patreon.com/Hefesto_Team)

</div>

Versão: 0.9.5.9 (alfa)

## O que é

Um serviço para Linux que faz o DualSense, do PS5, funcionar por inteiro no PC. Cada DualSense ligado vira um jogador, por cabo ou por Bluetooth, até quatro. Você configura tudo por uma janela com nove abas; há também um ícone na bandeja, uma interface de terminal e uma linha de comando.

- Gatilhos adaptativos (rígido, pulso, arco, galope, metralhadora e outros), cor da barra de luz, luz de jogador e força da vibração por motor, tudo por controle.
- Giroscópio, acelerômetro, touchpad, microfone e alto-falante de cada controle chegam ao jogo e ao sistema.
- O jogo pode enxergar um DualSense, um Xbox 360 ou um Nintendo Pro, ou falar direto com o controle físico.
- Botão trocado por outro, inclusive em jogos que não deixam remapear; mira pelo giroscópio no analógico escolhido (a Mira virtual); o controle como mouse e teclado, com teclado na tela.
- Perfis por jogo para Steam, Heroic (Epic · GOG) e Flatpak, que entram sozinhos quando o jogo abre; os outros lançadores chegam por [extensão](#extensões).
- Compatibilidade parcial com mods do aplicativo de terceiro (os modos de gatilho prontos viram o efeito mais próximo, não o byte do original; [udp-schema.md](docs/protocol/udp-schema.md), com um [exemplo](examples/) de integração por UDP) e socket JSON-RPC local ([ipc-unix-socket.md](docs/protocol/ipc-unix-socket.md)); o que se instala de fora é [extensão](#extensões).

Controles Nintendo Pro e 8BitDo também são reconhecidos, mas chegam ao jogo como o controle que já são.

## A janela

| Jogar | Gatilhos | Iluminação |
|---|---|---|
| ![Jogar](docs/usage/assets/aba-01-jogar.png) | ![Gatilhos](docs/usage/assets/aba-03-gatilhos.png) | ![Iluminação](docs/usage/assets/aba-04-iluminacao.png) |
| **Vibração** | **Navegação** | **Conexões** |
| ![Vibração](docs/usage/assets/aba-05-vibracao.png) | ![Navegação](docs/usage/assets/aba-06-navegacao.png) | ![Conexões](docs/usage/assets/aba-08-conexoes.png) |
| **Sistema** | **Perfis** | **Experimental** |
| ![Sistema](docs/usage/assets/aba-09-sistema.png) | ![Perfis](docs/usage/assets/aba-10-perfis.png) | ![Experimental](docs/usage/assets/aba-07-lancadores.png) |

O que cada aba faz: [abas.md](docs/usage/abas.md).

## Instalar

Você precisa de Linux com systemd (incluindo o `systemd-logind`), Python 3.10 ou mais novo e um DualSense ou DualSense Edge.

```bash
git clone https://github.com/Hefesto-Team/hefesto-dualsense4unix.git
cd hefesto-dualsense4unix
git checkout -B dev "$(git for-each-ref --sort=-v:refname --format='%(if)%(contents:signature)%(then)%(refname:strip=2)%(end)' 'refs/tags/v[0-9]*' | grep -m 1 .)"
./install.sh
```

O `git checkout` põe o clone na versão publicada mais nova (a tag assinada de número maior); sem ele, o clone nasce na ponta do `dev`, com as novidades do dia ainda sem publicação. Quem quer receber as novidades antes da publicação pula essa linha e, depois do `./install.sh`, escolhe o canal do `dev`: `.venv/bin/python -m hefesto_dualsense4unix.app.actions.atualizador --canal dev` (com `--canal publicado` volta às versões publicadas).

A pasta do clone é o Hefesto instalado: não a apague nem a mova depois do `./install.sh`. Quem a apagou clona de novo, em qualquer pasta, e roda `./uninstall.sh` de lá; o `hefesto-desinstalar` diz isso.

Não rode com `sudo` na frente: o instalador pede a senha uma vez e pergunta antes dos passos opcionais (sem terminal interativo, `./install.sh --yes`). Ele instala regras udev, serviços do systemd, quatro módulos de kernel via DKMS, parâmetros de boot e ajustes no Bluetooth e na Steam. Também grava três regras de administrador sem senha em `/etc/sudoers.d`, cria o grupo `hefesto` e, no Pop!_OS 24.04, troca o PipeWire e o WirePlumber por pacotes próprios (o som da sessão reinicia). Cada item tem opção para pular, e `./install.sh --dry-run` mostra o plano sem mudar nada. Com o Secure Boot ligado, registre a chave do DKMS que o instalador indicar e reinicie. Os pacotes prontos (`.deb`, Flatpak e AppImage) saem em cada versão na [página de releases](https://github.com/Hefesto-Team/hefesto-dualsense4unix/releases); qual arquivo serve a qual sistema, como conferir o download e como atualizar, os pacotes Arch, Fedora e Nix (o caminho testado é o `./install.sh`) e o `./uninstall.sh` estão em [instalacao.md](docs/usage/instalacao.md#pacotes).

Instalado assim, o Hefesto baixa a versão publicada mais nova (a tag assinada do projeto) quando a janela abre e só aceita o que vem com a assinatura do projeto; no canal do `dev`, baixa a ponta do ramo, com a mesma conferência. Com a **Atualização automática** ligada na aba Sistema, a versão entra ao fechar a janela; desligada, que é o padrão, a versão espera o **Atualizar tudo** em Atualizações. No canal das versões publicadas, a linha do Hefesto em Atualizações volta à versão de antes. Detalhes em [instalacao.md](docs/usage/instalacao.md).

Depois, abra o Hefesto pelo menu de aplicativos ou com `hefesto-dualsense4unix-gui`; o serviço passa a subir sozinho no login. Para parear por Bluetooth, ligue o Procurar na aba Conexões, segure PS + Create no controle e clique em Parear na linha dele.

## Usar

Na aba Jogar, o **Status** decide se o Hefesto fica entre o jogo e o controle, o **Modo** escolhe como o controle chega ao jogo, para todos os controles de uma vez (Sony DualSense, Xbox, Nintendo Pro, Steam Input, Navegação ou Nativo). As outras abas ajustam gatilhos, luz, vibração e sensores, e o Salvar Perfil guarda tudo no perfil ativo. Modo por jogo: [jogos-e-mascaras.md](docs/usage/jogos-e-mascaras.md). Atalhos no controle (PS + direcional troca o perfil; PS + R3 troca o modo de todos os controles, na ordem da barra da aba Jogar): [hotkeys.md](docs/usage/hotkeys.md).

```bash
hefesto-dualsense4unix status                    # serviço e controles
hefesto-dualsense4unix doctor                    # diagnóstico; --fix corrige o que puder
hefesto-dualsense4unix profile activate <nome>
hefesto-dualsense4unix gamepad on --flavor xbox  # o jogo vê um Xbox 360
hefesto-dualsense4unix tui                       # interface de terminal
```

Referência completa em [cli.md](docs/usage/cli.md).

## Extensões

Uma extensão acrescenta o que nem todo mundo usa. Cada uma mora no seu repositório, com o aviso de uso e os testes, e se instala na aba Experimental (**Instalar de um endereço**) ou com `hefesto-dualsense4unix mod instalar <endereço>`. O contrato está em [porta-das-modificacoes.md](docs/protocol/porta-das-modificacoes.md). O instalador já traz e liga o Modo imersão e o Gerenciador de tema; a extensão que você remover não volta sozinha.

| extensão | o que traz |
| --- | --- |
| [hefesto-mod-imersao](https://github.com/Hefesto-Team/hefesto-mod-imersao) | o Modo imersão: o controle reage ao que acontece no jogo, com o som, a vibração, a luz e os gatilhos |
| [hefesto-mod-tema](https://github.com/Hefesto-Team/hefesto-mod-tema) | o Gerenciador de tema da janela |
| [hefesto-mod-lutris](https://github.com/Hefesto-Team/hefesto-mod-lutris) | o Lutris e os jogos da biblioteca dele |
| [hefesto-mod-retroarch](https://github.com/Hefesto-Team/hefesto-mod-retroarch) | o RetroArch e os jogos das listas dele |
| [hefesto-mod-dolphin](https://github.com/Hefesto-Team/hefesto-mod-dolphin) | o Dolphin (GameCube e Wii) |
| [hefesto-mod-mgba](https://github.com/Hefesto-Team/hefesto-mod-mgba) | o mGBA (Game Boy e Game Boy Advance) |
| [hefesto-mod-azahar](https://github.com/Hefesto-Team/hefesto-mod-azahar) | o Azahar (Nintendo 3DS) |
| [hefesto-mod-kytyps5](https://github.com/Hefesto-Team/hefesto-mod-kytyps5) | o KytyPS5 (PlayStation 5) |

Nenhuma é afiliada às donas das marcas. Emulador é para o jogo que você comprou e copiou do seu próprio console: não baixe jogo pirata.

## Limitações

- É uma versão alfa, testada com controle em Pop!_OS 24.04 com COSMIC; as outras distribuições estão em [versoes-validadas.md](docs/usage/versoes-validadas.md). Sem `systemd-logind` (Alpine com OpenRC, Void, Artix), não funciona.
- A troca automática de perfil reconhece janelas X11 e XWayland (Steam e Proton incluídos) e as Wayland nativas no COSMIC e, com o `wlrctl`, nos compositores wlroots; no GNOME e no KDE, não.
- Pelo Bluetooth, enquanto um programa escuta o microfone, ele divide o rádio com os comandos do controle, e os pareamentos podem sumir por um defeito do BlueZ ([bluetooth.md](docs/usage/bluetooth.md)). O 8BitDo funciona no modo DirectInput/PS4, não no Switch ([troubleshooting-8bitdo.md](docs/usage/troubleshooting-8bitdo.md)).

Quando algo não funcionar, comece por `hefesto-dualsense4unix doctor` e por [troubleshooting.md](docs/usage/troubleshooting.md).

## As dez regras

O que vale para toda mudança, na ordem de importância; o que é cada uma, o porquê e como se confere estão em [REGRAS.md](docs/REGRAS.md).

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

## Contribuir

Para achar o que mexer no código, comece pela tabela «Onde está cada coisa» do [CONTRIBUTING.md](.github/CONTRIBUTING.md#onde-está-cada-coisa).

Issues são bem-vindas, inclusive relatos de outras distribuições com a saída de `hefesto-dualsense4unix doctor --para-colar`, que não traz o endereço do controle nem o nome da sua conta. Para mexer no código, abra uma issue antes: o pull request de quem ainda não contribuiu só é revisado depois dessa conversa. O guia está em [CONTRIBUTING.md](.github/CONTRIBUTING.md), e o projeto é escrito em português do Brasil. Se o Hefesto te ajuda, considere apoiar pelo [Patreon](https://www.patreon.com/Hefesto_Team).

## Quem faz

Criado por **[Vitória Maria](https://github.com/vitoriamariadb)**, a autora inicial, e feito hoje por quatro pessoas:
Vitória Maria, [André Farias](https://github.com/AndreBFarias), [Johnathan](https://github.com/Haktakai) e
[João V. Farias](https://github.com/BeyondMagic).

## Licença

GPL-3.0-or-later, exceto os módulos de kernel em `assets/dkms/`, que derivam do Linux e mantêm a licença do próprio cabeçalho: GPL-2.0-or-later para `hid-nintendo`, `hid-playstation` e `uhid`, GPL-2.0-or-later com um cabeçalho GPL-2.0 para `usb-f-hid`, e GPL-2.0 OR BSD-3-Clause para `rtw88-usb`. Eles são distribuídos como fonte e compilados na sua máquina pelo DKMS. As versões até a 0.9.5.1 saíram sob MIT, e cada cópia dessas versões segue sob a MIT. Detalhes em [LICENSE](LICENSE) e [NOTICE](NOTICE).
