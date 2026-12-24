<div align="center">

<img src="assets/appimage/Hefesto-Dualsense4Unix.png" width="120" alt="Logo do Hefesto">

# Hefesto - DualSense4Unix

O DualSense completo no Linux: gatilhos adaptativos, luz, vibração, giroscópio, áudio e até quatro jogadores.

[![Versão: 0.9.5.9 alfa](https://img.shields.io/badge/vers%C3%A3o-0.9.5.9%20alfa-6a3fb4.svg)](https://github.com/Hefesto-Team/hefesto-dualsense4unix/releases/latest)
[![Licença GPL-3.0-or-later](https://img.shields.io/badge/licen%C3%A7a-GPL--3.0--or--later-blue.svg)](LICENSE)
[![Plataforma Linux](https://img.shields.io/badge/plataforma-Linux-informational.svg)](docs/usage/versoes-validadas.md)

</div>

## O que é

Um serviço que faz o DualSense, do PS5, funcionar por inteiro no Linux, pelo cabo ou pelo Bluetooth. Cada controle
vira um jogador, até quatro, e tudo se ajusta numa janela.

- Gatilhos adaptativos, barra de luz, luz de jogador e vibração, por controle.
- Giroscópio, touchpad, microfone e alto-falante chegam ao jogo.
- O jogo pode ver um DualSense, um Xbox 360 ou um Nintendo Pro.
- Botão trocado, mira pelo giroscópio e o controle como mouse e teclado.
- Perfis por jogo para Steam, Heroic e Flatpak, que entram sozinhos quando o jogo abre.

| Jogar | Gatilhos | Iluminação |
|---|---|---|
| ![Jogar](docs/usage/assets/aba-01-jogar.png) | ![Gatilhos](docs/usage/assets/aba-03-gatilhos.png) | ![Iluminação](docs/usage/assets/aba-04-iluminacao.png) |
| **Vibração** | **Navegação** | **Conexões** |
| ![Vibração](docs/usage/assets/aba-05-vibracao.png) | ![Navegação](docs/usage/assets/aba-06-navegacao.png) | ![Conexões](docs/usage/assets/aba-08-conexoes.png) |
| **Sistema** | **Perfis** | **Experimental** |
| ![Sistema](docs/usage/assets/aba-09-sistema.png) | ![Perfis](docs/usage/assets/aba-10-perfis.png) | ![Experimental](docs/usage/assets/aba-07-lancadores.png) |

[As nove abas, uma a uma](docs/usage/abas.md).

## Instalar

Você precisa de Linux com systemd, Python 3.10 ou mais novo e um DualSense ou DualSense Edge.

```bash
git clone https://github.com/Hefesto-Team/hefesto-dualsense4unix.git
cd hefesto-dualsense4unix
git checkout -B dev "$(git for-each-ref --sort=-v:refname \
  --format='%(if)%(contents:signature)%(then)%(refname:strip=2)%(end)' \
  'refs/tags/v[0-9]*' | grep -m 1 .)"
./install.sh
```

- Não rode com `sudo` na frente: o instalador pede a senha uma vez.
- `./install.sh --dry-run` mostra o plano sem mudar nada.
- Os pacotes prontos (`.deb`, Flatpak e AppImage) saem em cada
  [versão publicada](https://github.com/Hefesto-Team/hefesto-dualsense4unix/releases).

O que o instalador muda no sistema, as atualizações e como desinstalar estão no
[guia de instalação](docs/usage/instalacao.md).

## Usar

1. Abra o Hefesto pelo menu de aplicativos.
2. Na aba Conexões, ligue o Procurar e segure PS + Create no controle.
3. Clique em Parear na linha dele.

Na aba Jogar, o Modo escolhe como o controle chega ao jogo. O resto está no [guia de uso](docs/usage/modos.md) e na
[documentação](https://hefesto-team.github.io/hefesto-dualsense4unix/wiki/Home/).

## Extensões

Uma extensão traz o que nem todo mundo usa e se instala na aba Experimental ou com
`hefesto-dualsense4unix mod instalar <endereço>`; o contrato está na
[porta das modificações](docs/protocol/porta-das-modificacoes.md). O instalador traz o Modo imersão e o Gerenciador
de tema, e a que você remover não volta.

| extensão | o que traz |
| --- | --- |
| [hefesto-mod-imersao](https://github.com/Hefesto-Team/hefesto-mod-imersao) | o controle reage ao jogo com som, vibração, luz e gatilhos |
| [hefesto-mod-tema](https://github.com/Hefesto-Team/hefesto-mod-tema) | o Gerenciador de tema da janela |
| [hefesto-mod-lutris](https://github.com/Hefesto-Team/hefesto-mod-lutris) | o Lutris e os jogos dele |
| [hefesto-mod-retroarch](https://github.com/Hefesto-Team/hefesto-mod-retroarch) | o RetroArch e os jogos dele |
| [hefesto-mod-dolphin](https://github.com/Hefesto-Team/hefesto-mod-dolphin) | o Dolphin (GameCube e Wii) |
| [hefesto-mod-mgba](https://github.com/Hefesto-Team/hefesto-mod-mgba) | o mGBA (Game Boy Advance) |
| [hefesto-mod-azahar](https://github.com/Hefesto-Team/hefesto-mod-azahar) | o Azahar (Nintendo 3DS) |
| [hefesto-mod-kytyps5](https://github.com/Hefesto-Team/hefesto-mod-kytyps5) | o KytyPS5 (PlayStation 5) |

Emulador é para o jogo que você comprou e copiou do seu console.

## Limitações

- Versão alfa, testada com controle no Pop!_OS 24.04 com COSMIC
  ([versões validadas](docs/usage/versoes-validadas.md)).
- Sem `systemd-logind` (Alpine, Void, Artix), não funciona.
- No GNOME e no KDE, o perfil não troca sozinho com jogo em janela Wayland nativa.

Quando algo falhar, rode `hefesto-dualsense4unix doctor` e veja o [guia de problemas](docs/usage/troubleshooting.md).

## As dez regras

O que vale para toda mudança, em ordem; o porquê está em [As dez regras do Hefesto](docs/REGRAS.md).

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

Issues são bem-vindas, com a saída de `hefesto-dualsense4unix doctor --para-colar`. Para mexer no código, abra uma
issue antes e leia o [guia de contribuição](.github/CONTRIBUTING.md#onde-está-cada-coisa), em português do Brasil. Se o Hefesto te ajuda, considere apoiar pelo [Patreon](https://www.patreon.com/Hefesto_Team).

## Quem faz

Feito por [Vitória Maria](https://github.com/vitoriamariadb), [André Farias](https://github.com/AndreBFarias),
[Johnathan](https://github.com/Haktakai) e [João V. Farias](https://github.com/BeyondMagic).

## Quem abriu o caminho

O Hefesto existe porque outras pessoas fizeram antes a parte mais difícil e publicaram. Obrigado.

- O controle, o som e a vibração pelo Bluetooth: Sdore (SAxense), awalol (DS5Dongle), TechAntohere (Senshi), Nielk1, the_al e romek77
  (dualshock-tools), nowrep (dualsensectl), Florian K. (pydualsense), dekuNukem e a Game Controller Collective Wiki.
- O Bluetooth e o som no Linux: BlueZ, PipeWire, WirePlumber, Opus e os autores dos módulos do Linux. <!-- ia-artifact:manter -->
- Os jogos: Wine, Proton, Proton-GE (GloriousEggroll), DXVK, VKD3D-Proton, umu e SDL.

A lista completa está no [NOTICE](NOTICE).

## Licença

GPL-3.0-or-later; os módulos de kernel em `assets/dkms/` seguem a licença do Linux, e as versões até a 0.9.5.1 saíram
sob MIT. Detalhes em [LICENSE](LICENSE) e [NOTICE](NOTICE).
