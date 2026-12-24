# Privacidade: o que o Hefesto lê, guarda e baixa

O Hefesto não pede conta, não mostra anúncio e não manda dado de uso a ninguém. O som do microfone, a imagem da tela e o
que acontece no jogo ficam no seu computador.

## O que ele lê

- Os controles ligados: botões, movimento, bateria, som e, em alguns modelos, a cor do plástico.
- A janela em foco e a biblioteca da Steam e dos outros lançadores, para trocar o perfil quando o jogo abre.
- O microfone do controle, que já vem ligado. A luz dele acesa diz que está captando; o botão do microfone desliga.
- A memória do jogo, só com a chave **Memória** daquele jogo ligada por você. Ela vem desligada. Num jogo com anticheat,
  ler a memória pode custar a conta: o Hefesto avisa antes.

Uma extensão é um programa à parte. Ela mostra as permissões que quer antes de ligar, inclusive a de usar a internet.

## O que ele guarda

- Perfis, preferências e o apelido de cada controle, em `~/.config/hefesto-dualsense4unix`.
- Dados, diários e downloads, nas pastas `hefesto-dualsense4unix` de `~/.local/share`, `~/.local/state` e `~/.cache`.
- Cópias dos pareamentos Bluetooth, em `/var/lib/hefesto-dualsense4unix/bt-bonds/`, que só o administrador lê.

O diário esconde o endereço dos controles, mas mostra o nome dos jogos e pode mostrar o caminho das suas pastas. Leia
antes de colar numa issue. Para apagar tudo, veja [como desinstalar](instalacao.md#desinstalar).

## O que ele busca na internet

Como em qualquer página, quem responde vê o seu endereço IP. O Hefesto não manda nome, conta nem número do controle.

| Quando | De onde | O que vem |
| --- | --- | --- |
| ao abrir a janela e, com ela fechada, no prazo escolhido em **Atualizações** | `github.com`, `api.github.com`, `www.kernel.org`, `gitlab.freedesktop.org`, o `pip` e a sua distribuição | se há versão nova do Hefesto e do que ele instalou |
| ao usar a aba Experimental | `raw.githubusercontent.com` | o catálogo das extensões, uma vez por dia |
| ao pedir o perfil da comunidade | `raw.githubusercontent.com` | o perfil do jogo; o pedido leva o número dele na Steam |
| a cada seis horas, com uma extensão instalada | o endereço dela | a versão nova da extensão |
| ao instalar e ao atualizar | o GitHub, o `pip`, a sua distribuição, `www.kernel.org`, `gitlab.freedesktop.org` e outros | os programas e as fontes que faltam |

A **Atualização automática** vem desligada: sem ela, o Hefesto diz que há versão nova e espera você.

## No site e no GitHub

O site não usa cookie nem mede visita. Quem o hospeda é o GitHub Pages, que registra o endereço IP de quem visita, e os
três selos do começo da página vêm de `img.shields.io`. O que você escreve numa issue ou num commit é público.

O Hefesto não tem conversa, compra nem anúncio. Para ter conta no GitHub é preciso ter 13 anos ou mais.

## Falar com a gente

Dúvida sobre os seus dados: abra uma [issue](https://github.com/Hefesto-Team/hefesto-dualsense4unix/issues/new/choose)
ou, em particular, um [relato privado](https://github.com/Hefesto-Team/hefesto-dualsense4unix/security/advisories/new).
