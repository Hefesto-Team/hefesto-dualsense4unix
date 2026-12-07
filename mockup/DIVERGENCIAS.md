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
- **06/12/2026** — a janela sai de novo do `janela_do_imersao.py`, com o topo da 07 já publicada: a dica do cadeado ganha o endereço `navegacao-trava-dica` e diz o combo que trava e destrava (de fábrica, «PS + Triângulo trava e destrava»), D-0512-A-TRAVA-SE-DESFAZ-PELO-GESTO-DO-PS. Nenhum pixel muda fora da dica. Até publicar, a página publicada da janela traz a dica sem o combo.
