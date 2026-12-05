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

## 01-jogar.html
- **05/12/2026** — a dica do cadeado do topo ganha o endereço `navegacao-trava-dica` e diz o combo que trava e destrava pela tabela dos gestos (de fábrica, «PS + Triângulo trava e destrava»), D-0512-A-TRAVA-SE-DESFAZ-PELO-GESTO-DO-PS. Até publicar, a página publicada traz a dica sem o combo.

## 03-gatilhos.html
- **05/12/2026** — a dica do cadeado do topo ganha o endereço `navegacao-trava-dica` e diz o combo que trava e destrava pela tabela dos gestos (de fábrica, «PS + Triângulo trava e destrava»), D-0512-A-TRAVA-SE-DESFAZ-PELO-GESTO-DO-PS. Até publicar, a página publicada traz a dica sem o combo.

## 04-iluminacao.html
- **05/12/2026** — a dica do cadeado do topo ganha o endereço `navegacao-trava-dica` e diz o combo que trava e destrava pela tabela dos gestos (de fábrica, «PS + Triângulo trava e destrava»), D-0512-A-TRAVA-SE-DESFAZ-PELO-GESTO-DO-PS. Até publicar, a página publicada traz a dica sem o combo.

## 05-vibracao.html
- **05/12/2026** — a dica do cadeado do topo ganha o endereço `navegacao-trava-dica` e diz o combo que trava e destrava pela tabela dos gestos (de fábrica, «PS + Triângulo trava e destrava»), D-0512-A-TRAVA-SE-DESFAZ-PELO-GESTO-DO-PS. Até publicar, a página publicada traz a dica sem o combo.

## 06-navegacao.html
- **05/12/2026** — a dica do cadeado do topo ganha o endereço `navegacao-trava-dica` e diz o combo que trava e destrava pela tabela dos gestos (de fábrica, «PS + Triângulo trava e destrava»), D-0512-A-TRAVA-SE-DESFAZ-PELO-GESTO-DO-PS. Até publicar, a página publicada traz a dica sem o combo. Na tabela dos gestos, a linha do PS + Triângulo nasce valendo com «Travar a navegação» (o mesmo ato trava e destrava, como o «Suspender mouse e teclado» suspende e devolve), toda lista dos gestos ganha a opção no grupo Hefesto e o Triângulo deixa de ser livre no «+ Gesto».
- **05/12/2026** — o «Para» da janela Acessibilidade mostra um chip por controle ligado, com a borda na cor do plástico, e o clique no chip (`ac-quem`) escolhe de quem é a janela; o botão «Acessibilidade» ganha o gesto `ac-abre`, que abre a janela no controle que a abriu pelo controle (pelo mouse, no primário). Cada controle tem o próprio rascunho e o próprio «Em todo perfil»; o «Guardar» grava todos os mexidos e o «Cancelar» descarta todos, D-0512-O-PARA-DA-ACESSIBILIDADE-TEM-UM-CHIP-POR-CONTROLE. Até publicar, a página publicada traz só o chip do primário, sem gesto.

## 07-lancadores.html
- **05/12/2026** — a dica do cadeado do topo ganha o endereço `navegacao-trava-dica` e diz o combo que trava e destrava pela tabela dos gestos (de fábrica, «PS + Triângulo trava e destrava»), D-0512-A-TRAVA-SE-DESFAZ-PELO-GESTO-DO-PS. Até publicar, a página publicada traz a dica sem o combo.

## 08-conexoes.html
- **05/12/2026** — a dica do cadeado do topo ganha o endereço `navegacao-trava-dica` e diz o combo que trava e destrava pela tabela dos gestos (de fábrica, «PS + Triângulo trava e destrava»), D-0512-A-TRAVA-SE-DESFAZ-PELO-GESTO-DO-PS. Até publicar, a página publicada traz a dica sem o combo.
- **05/12/2026** — a caixa do topo de cada adaptador da sala do rádio ganha `data-hef-ordem=".lugar"` e `data-hef-ordem-entrega="rd-reordenar"`: pelo controle, o X pega o adaptador, as setas o movem, o X o solta pelo mesmo `rd-reordenar` do arrasto e o O o devolve, D-0512-A-SALA-DO-RADIO-MUDA-PELO-PAINEL-E-PELA-ORDEM. Nada muda no que se vê. Até publicar, a página publicada traz a caixa do topo sem os dois atributos, e o controle não a alcança.
- **05/12/2026** — na janela «Usar como botões de», a peça do DualSense que já recebe uma tecla se pinta com o preenchimento roxo de `COR_DO_VISTO` (o mesmo da janela que testa o controle) no lugar do `drop-shadow`, que o WebKitGTK não pinta; o Pro e o 8BitDo perdem o `drop-shadow` e ficam com a `MARCADA_DO_MODELO`, D-0512-A-PECA-DO-ACIONADOR-ACENDE-PELO-PREENCHIMENTO. Até publicar, o exemplo da página publicada traz o `drop-shadow` velho (o produto escreve o CSS novo pela ponte).
- **05/12/2026** — na mesma janela, a tecla acesa da lista é só a marcada (`.ac-tecla:has(input:checked)`): o `.sel` que o servidor punha na primeira sai do CSS e da lista, e marcar outra tecla, pelo mouse ou pelo controle, não deixa duas acesas. Até publicar, a página publicada acende a primeira junto da marcada.

## 09-sistema.html
- **05/12/2026** — a dica do cadeado do topo ganha o endereço `navegacao-trava-dica` e diz o combo que trava e destrava pela tabela dos gestos (de fábrica, «PS + Triângulo trava e destrava»), D-0512-A-TRAVA-SE-DESFAZ-PELO-GESTO-DO-PS. Até publicar, a página publicada traz a dica sem o combo.

## 10-perfis.html
- **05/12/2026** — a dica do cadeado do topo ganha o endereço `navegacao-trava-dica` e diz o combo que trava e destrava pela tabela dos gestos (de fábrica, «PS + Triângulo trava e destrava»), D-0512-A-TRAVA-SE-DESFAZ-PELO-GESTO-DO-PS. Até publicar, a página publicada traz a dica sem o combo.
