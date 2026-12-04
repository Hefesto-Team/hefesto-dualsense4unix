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

<!-- Nenhuma aba em trabalho: o produto está igual ao desenho. -->

## 07-lancadores.html
- **04/12/2026** — a janela «Configurar» das extensões com a bolinha da aba de 24 px, o botão forte apagado pintado como todo apagado e as três dicas da chave do topo que não falam de aparelho (A-JANELA-DAS-EXTENSOES-TEM-ALVO-DE-CLIQUE-CONTRASTE-E-DICA-QUE-SERVEM-A-TODA-EXTENSAO-01, conjunto `pecas-da-janela-0312`). O `--publicar 07 janela-do-modo-imersao` é da costura. Até publicar, a janela já mostra as dicas novas (saem do pacote, a cada pintura) e segue com a bolinha de 18 px e o forte apagado roxo da folha publicada: nada some nem fica sem clique.

## janela-do-modo-imersao.html
- **04/12/2026** — a mesma janela «Configurar» da 07 (a bolinha de 24 px, o forte apagado e as dicas da chave), regerada pelo `janela_do_imersao.py`; publica-se junto com a 07, na costura. Até publicar, a página publicada do Modo imersão mostra as dicas novas (do pacote) com a bolinha de 18 px e o forte apagado roxo da folha de antes.

## calibrar-sensores.html
- **07/11/2026** — o desenho da mira com horizontal e vertical, o início do analógico, a velocidade do jogo e os passos do sentido e do início, em duas opções: `calibrar-sensores.html` (A, tudo na coluna da mira) e `escolha/calibrar-sensores-b.html` (B, os três passos na fita). Enquanto a escolha não vem, o produto continua com a sensibilidade única de hoje. Publicar a B é copiar esse arquivo por cima do `calibrar-sensores.html` antes do `--publicar`.
- **02/12/2026** — a borda do corpo do controle com a cor do plástico já está na página publicada (as duas regras de 01/12, e nada mais). O resto do desenho vai com a escolha da mira: a base comum de hoje (o menu do Exportar e a chave que diz ligada), o glifo do controle com a origem assada na matriz e a meta da CSP. Até publicar, a página publicada traz a base comum, o glifo e a falta da CSP de antes.
- **05/12/2026** — o controle se veste com as zonas do plástico (O-CONTROLE-DESENHADO-SE-VESTE-COM-AS-ZONAS-DO-PLASTICO-01, tom suave, votado em 05/12/2026): o forro do corpo e das peças e o touchpad inteiro. Vai com a escolha da mira; até publicar, o controle da página publicada continua só com o contorno.

## 07-lancadores.html
- **05/12/2026** — a escolha do cartão da janela da extensão cresce até caber a opção mais longa
  (A-ESCOLHA-DO-CARTAO-DA-EXTENSAO-MOSTRA-O-TEXTO-INTEIRO-01), à espera do `--publicar 07`. Até publicar, a
  página publicada mostra a escolha com 118 px, e a opção mais longa sai cortada; nada mais muda.

## janela-do-modo-imersao.html
- **05/12/2026** — a mesma regra da 07 para a escolha do cartão, à espera do
  `--publicar janela-do-modo-imersao`. Até publicar, a página publicada mostra a escolha com 118 px, e a opção
  mais longa sai cortada; nada mais muda.
