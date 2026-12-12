# Changelog

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/). A versão tem três números e, numa correção entre duas versões, quatro (0.9.5, 0.9.5.1); onde um formato exige três, a quarta casa vira metadado de build (`0.9.5+1`).

## [Unreleased]

### Mudado

- O repositório ficou com um terço do tamanho para quem lê, e a suíte inteira roda em cinco minutos de processamento. O guia em `.github/CONTRIBUTING.md` diz onde está cada coisa.

### Corrigido

- A vibração que o jogo já parou não volta mais quando a háptica fina troca de caminho no meio da partida.
- Na aba Jogar, o botão da rota do alto-falante acende sempre a rota que o controle está usando.
- A janela de Atualizações e o ícone da bandeja funcionam no Python 3.10.
- O diagnóstico deixa de acusar o broker quando ele recusa, como deve, um pedido de outra conta do computador.

## [0.9.5.4] — 2026-11-16

### Mudado

- A janela de configurar uma extensão mostra o controle com o mesmo desenho do Mapa dos controles, na cor do plástico de cada controle, e acende as peças que a extensão está mexendo naquele momento. A do Modo imersão ficou em quatro abas: Jogo, Sentidos, Efeitos e Ensinar este jogo.
- A permissão «aparelhos» de uma extensão mostra cada aparelho numa linha, com o nome dado pela extensão, o tipo, o fabricante e o modelo (VID:PID) e o nome do aparelho ligado. O «sim» vale só para os aparelhos aceitos: se uma atualização pedir outro, a extensão desliga e pede o «sim» de novo.

### Corrigido

- Nenhuma extensão abre controle, teclado ou mouse: o manifesto que declara um controle é recusado, e um aparelho que se apresenta como teclado, mouse ou controle nunca é entregue.

As versões anteriores estão nas [publicações](https://github.com/Hefesto-Team/hefesto-dualsense4unix/releases) e no histórico do git.
