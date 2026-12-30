[Português](ROTEIRO.md) · [English](ROTEIRO.en.md) · [Español](ROTEIRO.es.md)

# Para quem programa com um assistente

Este arquivo vale para qualquer assistente de código e para quem o usa. Não é preciso assistente, conta paga nem
chave para contribuir: tudo o que o projeto confere roda de graça na sua máquina.

## O comando

    bash scripts/dev_bootstrap.sh --with-tray   # uma vez: a .venv e os ganchos do git
    python3 scripts/conferir.py                 # sempre: confere o que mudou, conserta o que sabe e mostra o resto

O comando lê `docs/data/conferencia.csv`, a mesma lista que os ganchos e o GitHub usam. Rode-o antes de pedir a
revisão e resolva o que sair como `FALTA`; aviso não impede a entrada. Com `--conteiner`, roda num Ubuntu limpo.

## O que vale aqui

- As dez regras estão em [REGRAS.md](../docs/REGRAS.md); as decisões que o código segue, em [ADR.md](../docs/ADR.md).
- Onde está cada coisa: [CONTRIBUTING.md](CONTRIBUTING.md#onde-está-cada-coisa).
- Português do Brasil com acentuação em código, texto e commit; `tipo(escopo): o que muda`.
- Código sem comentário nem docstring: o gancho do commit tira sozinho.
- O teste prova comportamento e reprova quando a correção é arrancada.
- Nunca o endereço de um controle de verdade, número de série, nome de pessoa, e-mail ou caminho da sua máquina.
- A tela muda só com o desenho aprovado por quem mantém.
- O commit e o pull request não levam assinatura nem marca do assistente.

## O que o assistente não faz

- Não roda `install.sh`, `uninstall.sh` nem comando com `sudo`.
- Não pula gancho (`--no-verify`) nem muda os fluxos em `.github/workflows/` para passar.
- Não afrouxa teste nem régua para ficar verde: se a régua está errada, diga isso no pull request.
