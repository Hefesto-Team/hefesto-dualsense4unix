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

## 06-navegacao.html
- **29/11/2026** — as duas dicas do «Na Steam» («A Steam abre no Big Picture» e «A Steam navega como está, sem o Big Picture»), o desenho A escolhido; o `--publicar 06` leva ao produto. Até publicar, o «Steam padrão» grava e o botão acende pelo que o daemon guardou, e as duas opções seguem sem a dica na página publicada. O gerador também traz o `base-comum.js` de hoje (o `aria-checked` das chaves acesas), que a página publicada ainda não tem.

---

## 07-lancadores.html
- **29/11/2026** — a chave «Barrada», em laranja, da extensão ligada cujos pedidos a porta recusa (desenho A), e a recusa do tema e a nota da opção em laranja em vez de vermelho (desenho A). Até publicar, a página publicada mostra a recusa em vermelho, e a chave «Barrada» sai com o texto e a dica na cor verde da «Ligada».

## janela-do-modo-imersao.html
- **29/11/2026** — a recusa do tema e a nota da opção em laranja em vez de vermelho (desenho A). Até publicar, a janela publicada mostra as duas em vermelho.

---

## calibrar-sensores.html
- **07/11/2026** — o desenho da mira com horizontal e vertical, o início do analógico, a velocidade do jogo e os passos do sentido e do início, em duas opções: `calibrar-sensores.html` (A, tudo na coluna da mira) e `escolha/calibrar-sensores-b.html` (B, os três passos na fita). Enquanto a escolha não vem, o produto continua com a sensibilidade única de hoje. Publicar a B é copiar esse arquivo por cima do `calibrar-sensores.html` antes do `--publicar`.
