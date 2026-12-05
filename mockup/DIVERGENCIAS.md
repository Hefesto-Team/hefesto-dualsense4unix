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
- **05/12/2026** — a linha «O quanto um gesto anda» troca a barra única por duas barras empilhadas, «Esquerda e direita» e «Cima e baixo», de 0 a 10, cada uma com o seu número e a dica do 0 (D-0512-A-MIRA-PARTE-O-GESTO-EM-DUAS-BARRAS, por delegação, a validar). As opções a e b de 07/11, recusadas em 19/11, saíram do gerador. Até publicar, a página publicada mostra a barra única de 1 a 12, que o pacote já não pinta nem atende: o gesto da barra única saiu com o `sensibilidade` do `mira.set`.
- **02/12/2026** — a borda do corpo do controle com a cor do plástico já está na página publicada (as duas regras de 01/12, e nada mais). O resto do desenho vai com a escolha da mira: a base comum de hoje (o menu do Exportar e a chave que diz ligada), o glifo do controle com a origem assada na matriz e a meta da CSP. Até publicar, a página publicada traz a base comum, o glifo e a falta da CSP de antes.
- **05/12/2026** — o controle se veste com as zonas do plástico (O-CONTROLE-DESENHADO-SE-VESTE-COM-AS-ZONAS-DO-PLASTICO-01, tom suave, votado em 05/12/2026): o forro do corpo e das peças e o touchpad inteiro. Vai com a escolha da mira; até publicar, o controle da página publicada continua só com o contorno.

## 10-perfis.html
- **05/12/2026** — a dica dos comandos virtuais de cada controle diz o quanto o gesto anda nos dois eixos, com as palavras das barras da Calibrar (D-0512-A-MIRA-PARTE-O-GESTO-EM-DUAS-BARRAS). Até publicar, a dica do arquivo publicado diz o número único de antes até o primeiro tique, que a reescreve pelo pacote.
