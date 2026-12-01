# As abas em trabalho no desenho

Toda seção aqui é uma aba cujo **desenho já andou** e cujo **produto ainda não
recebeu** — porque ainda não recebeu o OK. O
`scripts/check_o_desenho_aprovado.py` lê este arquivo; a aba que não estiver
aqui, ele reprova.

**A direção é `mockup/` → `layout/`.** O `mockup/` é o desenho de hoje; o produto
só recebe quando a aba é aprovada **inteira**, que é a escolha de
31/08/2026 — nem a cada ponto, nem só no fim da lista.

**Formato** — uma seção por página, com data e o ponto que está aberto:

```
## 01-jogar.html
- **DD/MM/AAAA** — o ponto da lista que está aberto na aba.
```

Quando a aba for aprovada, `--publicar NN` leva o desenho ao produto e **apaga a
seção daqui**: a aba deixou de estar em trabalho.

---

## calibrar-sensores.html
- **07/11/2026** — o desenho da mira com horizontal e vertical, o início do analógico, a velocidade do jogo e os passos do sentido e do início, em duas opções: `calibrar-sensores.html` (A, tudo na coluna da mira) e `escolha/calibrar-sensores-b.html` (B, os três passos na fita). Enquanto a escolha não vem, o produto continua com a sensibilidade única de hoje. Publicar a B é copiar esse arquivo por cima do `calibrar-sensores.html` antes do `--publicar`.

## 01-jogar.html
- **01/12/2026** — a barra de modos troca de lugar o «Nintendo Pro» e a «Navegação»: o Ligado fica com Sony DualSense · Xbox · Navegação e o Desligado com Nativo · Steam Input · Nintendo Pro. Até publicar, o produto continua com a ordem de hoje: Sony DualSense · Xbox · Nintendo Pro no Ligado e Nativo · Steam Input · Navegação no Desligado.
- **01/12/2026** — os Primeiros passos viram uma seção própria no topo da Jogar, acima do Status, em ciano: «○ Primeiros passos · Falta medir as entradas USB · Continuar», sem jeito de esconder; o clique abre a página dos Primeiros passos. Enquanto a seção está, o Status e os controles ficam apagados e sem clique, e a mesa aparece sem controle (a leitura dos controles espera a introdução acabar); quando os passos acabam (o «Já medi todas» conta), a seção some e a tela volta ao normal. A faixa do topo («Faltam N passos…», o «Ver» e o ×) sai. Até publicar, a Jogar não tem a seção, lê os controles desde o começo e a faixa continua.

## 03-gatilhos.html
- **01/12/2026** — a linha «Intensidade do gatilho» copia o deslizante da Vibração 05-a: o número encosta no deslizante (o vão entre os dois cai de 8 para 6 px) e o deslizante cresce de 103 para 121 px no tamanho do desenho, de 35 para 53 px na janela estreita. Até publicar, o produto continua com o deslizante curto e o vão de 8 px.

## 08-conexoes.html
- **01/12/2026** — o Diagnóstico só mostra a versão do firmware: a linha entra em «Tudo certo» com a versão lida, sem «Anterior ao 0x0224», sem «Há a 0x…», sem o botão «Como atualizar», e a dica do botão «Diagnóstico» deixa de dizer «e avisa do firmware». Até publicar, a janela viva já mostra só a versão (o conteúdo vem do produto), mas a página publicada ainda traz o exemplo antigo da janela com o aviso do firmware e a dica do botão com «e avisa do firmware».
