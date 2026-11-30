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

## janela-do-modo-imersao.html
- **30/11/2026** — o gerador `janela_do_imersao.py` reescreveu o desenho com a base comum de hoje, a poda do CSS (1e80fe8d7), a vitrine e o menu Exportar; nada muda no que o gerador já desenhava. Até publicar, a janela publicada segue sem a vitrine (`vitrine-lista`, `vit-conta`, `instalar-da-vitrine`) e sem o Exportar da base comum: quem usa vê a janela de 29/11 inteira, sem botão morto. Publica-se na costura com `--publicar janela-do-modo-imersao.html`, que apaga esta seção.

## mapa-do-radio.html
- **30/11/2026** — o desenho congelado recebeu os blocos da base comum de hoje (677f6753d, 1fb60916f, d074552d9); o resto da página não muda. Até publicar, o mapa publicado segue sem o Exportar da base comum e mostra o mesmo mapa de hoje. Publica-se na costura com `--publicar mapa-do-radio.html`, que apaga esta seção.

## calibrar-sensores.html
- **07/11/2026** — o desenho da mira com horizontal e vertical, o início do analógico, a velocidade do jogo e os passos do sentido e do início, em duas opções: `calibrar-sensores.html` (A, tudo na coluna da mira) e `escolha/calibrar-sensores-b.html` (B, os três passos na fita). Enquanto a escolha não vem, o produto continua com a sensibilidade única de hoje. Publicar a B é copiar esse arquivo por cima do `calibrar-sensores.html` antes do `--publicar`.
