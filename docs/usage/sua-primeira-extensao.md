# Sua primeira extensão

Uma extensão é uma pasta com um `hefesto-mod.json` na raiz e um processo que fala com o Hefesto pela
porta das modificações ([o contrato](../protocol/porta-das-modificacoes.md),
[ADR-021](../adr/021-modificacoes-por-processo.md)). O Hefesto a abre fora do serviço, numa caixa, só
com as permissões que quem usa aceitou. Três comandos levam da pasta vazia à extensão no cartão.

## 1. Criar

    hefesto-dualsense4unix mod novo minha-luz

A pasta `hefesto-mod-minha-luz` nasce com:

| arquivo | o que é |
| --- | --- |
| `hefesto-mod.json` | o manifesto: id, nome, versão, a faixa da porta (`>=2,<3`), a licença e as permissões |
| `servidor.py` | o exemplo: ao abrir, pisca a luz de cada controle ligado, um por um (cabo e rádio, de P1 a P4) | <!-- ref-externa: arquivo da extensão nova, não deste repositório -->
| `hefesto_mod.py` | o kit, um arquivo só, só com a biblioteca padrão: copie, nunca edite |
| `testes/test_servidor.py` | a prova do exemplo com a porta de mentira, sem o Hefesto | <!-- ref-externa: arquivo da extensão nova, não deste repositório -->
| `LICENSE`, `pytest.ini`, `.gitignore`, `README.md`, `.github/workflows/ci.yml` | o molde de um repositório |

## 2. Conferir

    hefesto-dualsense4unix mod validar hefesto-mod-minha-luz

Lê o manifesto como o instalador o lê e diz a frase do que está errado: campo fora da forma, faixa da
porta que este Hefesto não fala, arquivo do processo que falta na pasta, `hefesto_mod.py` de uma
versão mais velha que a deste Hefesto. Nada é instalado.

## 3. Instalar e ligar

    hefesto-dualsense4unix mod instalar hefesto-mod-minha-luz
    hefesto-dualsense4unix mod ligar minha-luz

A extensão aparece no cartão da aba Experimental. Ao ligar, o exemplo pisca a luz de cada controle da
lista, um por um. Se algo não abre, o que a extensão escreveu está em:

    hefesto-dualsense4unix mod diario minha-luz

O diário junta a saída do processo (o `diario()` do kit escreve nele) e os gestos que tocaram a
extensão, a linha mais nova primeiro.

## O que o kit entrega

| nome | para que serve |
| --- | --- |
| `Porta`, `RecusaDaPorta`, `abrir_a_porta` | o cliente: `await porta.pedir("luz.set", {...})`; o `error` da porta vira `RecusaDaPorta` com o `codigo` |
| `ambiente_do_hefesto`, `ler_as_opcoes` | as variáveis `HEFESTO_MOD_*` e as escolhas de quem usa, com o valor do jogo em cena |
| `fim_pelo_sinal`, `esperar_o_fim`, `rodar` | o sinal de parar do Hefesto acende o evento, a espera o aguarda; fora do Hefesto o processo sai com a frase no diário |
| `diario` | uma linha no diário da extensão |
| `ler_com_teto`, `varrer`, `lista_do_qsettings`, `Leitura` | os leitores de arquivo alheio: bytes com teto e o aviso do corte, varredura por `os.scandir` com teto de entradas e de tempo, a lista do QSettings |
| `PortaDeMentira` | uma porta de verdade num socket de mentira, com quatro controles (dois no cabo, dois no rádio), que anota cada pedido |

`python3 hefesto_mod.py versao` diz a versão do kit. Quando o Hefesto traz um kit novo, a cópia velha
da pasta é a que o `mod validar` acusa.

## O que a extensão pode e o que não pode

A extensão só faz o que o manifesto pede e quem usa aceitou: `ler:conexao` para a lista de controles,
`escrever:luz` para a luz. Os `uniq` que a extensão recebe são apelidos (`ctl-` e 20 letras), nunca o endereço
do aparelho, e valem nos quatro controles. O árbitro do serviço decide quando dois pedidos disputam a
mesma luz (`{status: "coberto"}`).

## E o plugin de antes?

O `plugin` do [ADR-017](../adr/017-plugin-system.md) segue vivo, mas roda dentro do serviço, sem caixa,
escreve só no controle primário e passa por fora do árbitro. A extensão é o caminho para qualquer
coisa nova.
