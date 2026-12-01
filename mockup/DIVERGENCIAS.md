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

## 03-gatilhos.html
- **01/12/2026** — a opção «Do estilo» do «Efeito do gatilho» diz o efeito que o estilo do perfil dá àquele gatilho («Do estilo · Peso leve» no L2 e «Do estilo · Metralhadora» no R2 do FPS da cena). Até publicar, o produto continua mostrando só «Do estilo».

## 05-vibracao.html
- **01/12/2026** — a opção «Do estilo» das duas listas da coluna diz o que é: no «Efeito háptico», a forma do estilo («Do estilo · Toque»); no «Padrão dos motores», o padrão e o gatilho em que ele cai («Do estilo · Coice no L2» no FPS da cena, que a arma deixa fora do R2). O texto da opção tem endereço próprio para o pintor. Até publicar, o produto continua mostrando só «Do estilo».
