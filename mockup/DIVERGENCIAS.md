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

## calibrar-sensores.html
- **07/11/2026** — o desenho da mira com horizontal e vertical, o início do analógico, a velocidade do jogo e os passos do sentido e do início, em duas opções: `calibrar-sensores.html` (A, tudo na coluna da mira) e `escolha/calibrar-sensores-b.html` (B, os três passos na fita). Enquanto a escolha não vem, o produto continua com a sensibilidade única de hoje. Publicar a B é copiar esse arquivo por cima do `calibrar-sensores.html` antes do `--publicar`.
- **02/12/2026** — a borda do corpo do controle com a cor do plástico já está na página publicada (as duas regras de 01/12, e nada mais). O resto do desenho vai com a escolha da mira: a base comum de hoje (o menu do Exportar e a chave que diz ligada), o glifo do controle com a origem assada na matriz e a meta da CSP. Até publicar, a página publicada traz a base comum, o glifo e a falta da CSP de antes.

## 08-conexoes.html
- **03/12/2026** — a dica do «só este» do cartão da Gestão diz a volta («Outro clique volta a todos.»), pela D-0312-O-SEGUNDO-CLIQUE-NO-SO-ESTE-DEVOLVE-A-TODOS. Até publicar, o produto já alterna no segundo clique e a dica da página segue a de antes.

## mapa-do-controle.html
- **03/12/2026** — o glifo do desenho ganha piso de contraste de 3:1 (a cor real do símbolo quando se lê; a mesma matiz clareada ou escurecida quando não), e o glifo sobre o miolo aceso do analógico escurece, pela D-0312-O-GLIFO-DO-MAPA-TEM-PISO-DE-CONTRASTE. Até publicar, o produto abre a página de antes, com os símbolos da face a 2,5:1 em 25 modelos.
