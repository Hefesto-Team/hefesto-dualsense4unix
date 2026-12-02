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
- **01/12/2026** — a borda do corpo do controle desenhado tem a cor do plástico dele, grossa como no Mapa do controle (o anel cheio e o traço de 0,42 por cima, no `ds_limpo.svg`), e as camadas de recurso apagadas não cobrem mais o corpo; controle de cor não lida fica no neutro. Até publicar, o ícone de cada controle tem o anel fino e as camadas do giroscópio, do acelerômetro, da bateria e dos motores por cima.

## 01-jogar.html
- **01/12/2026** — a barra de modos troca de lugar o «Nintendo Pro» e a «Navegação»: o Ligado fica com Sony DualSense · Xbox · Navegação e o Desligado com Nativo · Steam Input · Nintendo Pro. Até publicar, a página do produto continua com a ordem de hoje: Sony DualSense · Xbox · Nintendo Pro no Ligado e Nativo · Steam Input · Navegação no Desligado. O código do produto já segue a barra nova (a Navegação acende o «Ligado», o Nintendo Pro o «Desligado», na Jogar e na bandeja): a 01 se publica no mesmo install, senão o botão aceso fica no grupo escondido.
- **01/12/2026** — os Primeiros passos viram uma seção própria no topo da Jogar, acima do Status, em ciano: «○ Primeiros passos · Falta medir as entradas USB · Continuar», sem jeito de esconder; o clique abre a página dos Primeiros passos. Enquanto a seção está, o Status e os controles ficam apagados e sem clique, e a mesa aparece sem controle (a leitura dos controles espera a introdução acabar); quando os passos acabam (o «Já medi todas» conta), a seção some e a tela volta ao normal. A faixa do topo («Faltam N passos…», o «Ver» e o ×) sai. Até publicar, a Jogar não tem a seção, lê os controles desde o começo e a faixa continua.
- **01/12/2026** — a dica do «Salvar perfil» congelada no rodapé (`fim.html`) diz «Grava no computador.», que é o que o Salvar faz sem perfil ativo. Até publicar, a página traz «Grava no perfil ativo. É onde a mudança vai cair.» até o primeiro tique pintar a dica certa.
- **01/12/2026** — a dica do «Status» diz «Como o controle chega ao jogo. PS + R3 gira a barra»: o PS + R3 passa ao modo à direita na barra, os seis na ordem da barra (Sony DualSense, Xbox, Navegação, Nativo, Steam Input, Nintendo Pro), e do último volta ao primeiro. Até publicar, a dica diz «PS + R3 pula». O código do produto já gira a barra inteira.
- **01/12/2026** — os Primeiros passos viram uma seção própria no topo da Jogar, acima do Status, em ciano: «○ Primeiros passos · Falta medir as entradas USB · Continuar», sem jeito de esconder; o clique abre a página dos Primeiros passos. Enquanto a seção está, o Status e os controles ficam apagados e sem clique, e a mesa aparece sem controle (a leitura dos controles espera a introdução acabar); quando os passos acabam (o «Já medi todas» conta), a seção some e a tela volta ao normal. A faixa do topo («Faltam N passos…», o «Ver» e o ×) sai. Até publicar, a Jogar não tem a seção e lê os controles desde o começo, e a faixa do topo já saiu do produto.

## 03-gatilhos.html
- **01/12/2026** — a linha «Intensidade do gatilho» copia o deslizante da Vibração 05-a: o número encosta no deslizante (o vão entre os dois cai de 8 para 6 px) e o deslizante cresce de 103 para 121 px no tamanho do desenho, de 35 para 53 px na janela estreita. Até publicar, o produto continua com o deslizante curto e o vão de 8 px.
- **01/12/2026** — a dica do «Salvar perfil» congelada no rodapé (`fim.html`) diz «Grava no computador.», que é o que o Salvar faz sem perfil ativo. Até publicar, a página traz «Grava no perfil ativo. É onde a mudança vai cair.» até o primeiro tique pintar a dica certa.

## 08-conexoes.html
- **01/12/2026** — o Diagnóstico só mostra a versão do firmware: a linha entra em «Tudo certo» com a versão lida, sem «Anterior ao 0x0224», sem «Há a 0x…», sem o botão «Como atualizar», e a dica do botão «Diagnóstico» deixa de dizer «e avisa do firmware». Até publicar, a janela viva já mostra só a versão (o conteúdo vem do produto), mas a página publicada ainda traz o exemplo antigo da janela com o aviso do firmware e a dica do botão com «e avisa do firmware».
- **01/12/2026** — a borda do corpo do controle desenhado tem a cor do plástico dele, grossa como no Mapa do controle (o anel cheio e o traço de 0,42 por cima, no `ds_limpo.svg`), e as camadas de recurso apagadas não cobrem mais o corpo; controle de cor não lida fica no neutro. Na janela «Testar o controle» (e na «Acionador USB»), o desenho deixa de sair cinza: as camadas do giroscópio, do acelerômetro, da bateria e dos motores ficavam por cima do corpo. Na «Testar o controle», o botão já apertado fica com a cor dele (`#bd93f9`), que antes perdia para o plástico. Até publicar, as duas janelas mostram o corpo cinza e o já apertado só com o brilho; a linha de cada controle, o anel fino.
- **01/12/2026** — a dica do «Salvar perfil» congelada no rodapé (`fim.html`) diz «Grava no computador.», que é o que o Salvar faz sem perfil ativo. Até publicar, a página traz «Grava no perfil ativo. É onde a mudança vai cair.» até o primeiro tique pintar a dica certa.
- **01/12/2026** — o campo «Nome da entrada» do Mapear aceita 24 letras, o que o produto grava. Até publicar, a página publicada aceita 32 e o produto recusa de 25 em diante.
- **01/12/2026** — os quatro controles de exemplo são os da `monta.MESA` em toda aba (P1 Cosmic Red, P2 Starlight Blue, P3 Galactic Purple, P4 White): o acionador USB lista os quatro nessa ordem, e o controle que não conectou no rádio tem o Cosmic Red da casca do CSV das cores (`#ae335a`, antes `#b5232e`). Até publicar, a página publicada traz a ordem e o vermelho de antes.

## 04-iluminacao.html
- **01/12/2026** — a borda do corpo do controle desenhado tem a cor do plástico dele, grossa como no Mapa do controle (o anel cheio e o traço de 0,42 por cima, no `ds_limpo.svg`), e as camadas de recurso apagadas não cobrem mais o corpo; controle de cor não lida fica no neutro. Até publicar, o anel do corpo é fino.
- **01/12/2026** — a dica do «Salvar perfil» congelada no rodapé (`fim.html`) diz «Grava no computador.», que é o que o Salvar faz sem perfil ativo. Até publicar, a página traz «Grava no perfil ativo. É onde a mudança vai cair.» até o primeiro tique pintar a dica certa.

## 05-vibracao.html
- **01/12/2026** — a borda do corpo do controle desenhado tem a cor do plástico dele, grossa como no Mapa do controle (o anel cheio e o traço de 0,42 por cima, no `ds_limpo.svg`), e as camadas de recurso apagadas não cobrem mais o corpo; controle de cor não lida fica no neutro. Até publicar, o anel do corpo é fino.
- **01/12/2026** — a dica do «Salvar perfil» congelada no rodapé (`fim.html`) diz «Grava no computador.», que é o que o Salvar faz sem perfil ativo. Até publicar, a página traz «Grava no perfil ativo. É onde a mudança vai cair.» até o primeiro tique pintar a dica certa.

## mapa-do-controle.html
- **01/12/2026** — a folha das cores do desenho ganhou as duas regras da borda do plástico e das camadas apagadas; no Mapa as duas repetem o que a folha do Mapa já fazia, e a tela não muda. Até publicar, a página publicada traz a folha de antes.
- **01/12/2026** — a Gestão de controles com os avisos num letreiro e o cartão em duas linhas. Os cartões de aviso da primeira fileira viram uma linha só no topo, na altura, na borda e no raio da faixa dos Primeiros passos, em laranja, em que os avisos correm da direita para a esquerda com o botão e o X junto, param sob o ponteiro e, com o movimento reduzido, trocam um a um; sem aviso, a linha some (sai também o «Tudo certo»). O cartão de cada jogador fica com o desenho e o título na primeira linha e o «Diagnóstico» e o «Apoia» lado a lado na segunda; as linhas do microfone, do alto-falante e do «Visto como» saem do cartão, e o microfone e o «Visto como» entram no Diagnóstico. Os quatro cartões têm a mesma altura e o nome do lugar sem controle fica no centro. Até publicar, o `html_das_dicas` já emite o letreiro, que a página publicada não sabe desenhar (os avisos saem soltos, uma linha embaixo da outra, sem correr), o pacote não escreve mais as linhas do cartão (a página publicada as mostra com o texto do desenho de antes) e o Diagnóstico já traz o microfone e o «Visto como». O `--publicar 08` vai na mesma costura.

## 06-navegacao.html
- **01/12/2026** — «Permitir navegação» com três pílulas que acendem e apagam sozinhas (Interna, Steam, Uso geral; de fábrica Interna e Uso geral); «Na Steam» só aparece com a Steam acesa, e «Os botões» e as opções do mouse esmaecem sem o Uso geral. O código já segue as pílulas (o gesto acende e apaga a clicada, e a pintura usa `permitir-interna`, `permitir-steam`, `permitir-uso-geral` e `steam-permitida`): a 06 se publica no mesmo install, senão as três rádios de hoje ficam sem pintura.
- **01/12/2026** — o `--texto-mudo` e o `--comment` do Mapa passam a ser os do `:root` do topo (`#9a9eb8` e `#8896c4`), com o contraste de 4,5:1 contra o fundo que o tema exige (o `--comment` era `#6272a4`, a 3,36:1). Até publicar, a página publicada traz os tons de antes.
## mapa-do-radio.html
- **01/12/2026** — os quatro controles de exemplo do mapa são os da `monta.MESA`: o P3 é Galactic Purple e o P4 é White, com a cor da casca do CSV das cores (antes o P3 era Nova Pink e o P4 Galactic Purple). Até publicar, a página publicada traz os de antes.
## janela-do-modo-imersao.html
- **01/12/2026** — os quatro controles de exemplo da janela são os da `monta.MESA`: P1 Cosmic Red, P2 Starlight Blue, P3 Galactic Purple, P4 White (antes P1 Starlight Blue, P2 Cosmic Red, P3 White, P4 Galactic Purple). Até publicar, a página publicada traz a ordem de antes.
- **01/12/2026** — o PS + L3 fica livre: a linha dele nos «Gestos do PS» nasce em «— Nada —», e a lista de ações perde o grupo «Máscara» com o «Próxima máscara» (só o PS + R3 gira a barra da aba Jogar). Até publicar, a página do produto mostra o L3 em «Próxima máscara» e oferece o grupo; o produto já trata o L3 como livre e não conhece mais o «Próxima máscara» (escolhê-lo na página velha abre o seletor do script): a 06 se publica no mesmo install.
