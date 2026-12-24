# Contribuindo

Como ajudar o Hefesto, onde está cada coisa e como as peças falam. Três jeitos de ajudar, do mais
simples ao mais fundo:

1. **Contar como foi.** Um problema ou uma ideia vira uma [issue](https://github.com/Hefesto-Team/hefesto-dualsense4unix/issues/new/choose); dúvida de uso vai para as [Discussões](https://github.com/Hefesto-Team/hefesto-dualsense4unix/discussions/categories/q-a).
2. **Medir.** Cole na issue a saída de `hefesto-dualsense4unix doctor --para-colar`. Ela não traz o endereço do controle nem o nome da sua conta.
3. **Mexer no código.** Combine antes numa issue; o que já está em andamento está nas [issues abertas](https://github.com/Hefesto-Team/hefesto-dualsense4unix/issues). Quem contribui entra no `.mailmap`, e daí em diante o pull request é revisado.

Ao enviar uma contribuição, você declara que o trabalho é seu, ou que pode enviá-lo, e o publica sob a GPL-3.0-or-later, a
licença do projeto. O nome e o e-mail do commit e do `.mailmap` ficam públicos para sempre; para esconder o seu, use o
[e-mail noreply do GitHub](https://docs.github.com/pt/account-and-profile/setting-up-and-managing-your-personal-account-on-github/managing-email-preferences/setting-your-commit-email-address).

## Começar

```bash
bash scripts/dev_bootstrap.sh --with-tray           # a .venv, com o GTK; sem senha, diz o que falta no sistema
bash scripts/github/assinar-commits.sh --aplicar    # o dev e o main só aceitam commit assinado
git config core.hooksPath scripts/hooks              # confere e emagrece cada commit antes de gravar
HEFESTO_NA_TELA=1 ./run.sh --dev                    # abre a janela com um controle simulado, num lar provisório
```

O trabalho do dia entra no `dev`. O `main` só recebe versão pronta.

## Onde está cada coisa

Tudo em `src/hefesto_dualsense4unix/`:

| quero mexer em | abro |
| --- | --- |
| o serviço, o laço e o que ele liga | `daemon/lifecycle.py`, `daemon/subsystems/` |
| o serviço que abre o nó do controle para a sessão | `broker/hidraw_broker.py` |
| o socket que a janela e a linha de comando usam | `daemon/ipc_handlers.py` |
| falar com o controle: luz, gatilho, vibração | `core/` |
| o rádio, o som, a Steam, o Proton e o controle virtual | `integrations/` |
| os perfis por jogo | `profiles/` |
| o que cada aba faz ao clicar | `interface/pacotes/aNN_*.py` |
| o desenho de cada aba | `interface/abaNN.py` gera `interface/paginas/NN-*.html`, fora do git: `python -m hefesto_dualsense4unix.interface.gerar` refaz todas, e a instalação e os testes refazem sozinhos |
| a janela em si | `interface/hefesto_vivo.py` |
| o que a janela e a bandeja fazem ao abrir e a cada ação | `app/`, `app/actions/` |
| a linha de comando e a interface de terminal | `cli/`, `tui/` |
| as extensões | `mods/`; o contrato está em `docs/protocol/porta-das-modificacoes.md` |
| caminhos, diário, instância única e o que mais é de todos | `utils/` |
| o controle simulado dos testes e do `--dev` | `testing/fake_controller.py` |

Fora de `src/`: `install.sh` e `packaging/` instalam, `assets/` guarda o que vai para o sistema (udev, systemd, módulos do
kernel), `docs/usage/` é de quem usa e `docs/protocol/` é o protocolo dos controles.

Um quinto do repositório não ajuda a entender o projeto; deixe fora da leitura (o `.ignore` já diz isso às buscas): `interface/paginas/` (sai dos `abaNN.py`),
`assets/dkms/`, `assets/*-backport/`, `tests/fixtures/`, `locale/`, `po/` e os `.svg`.

## Como as peças falam

O serviço é um processo de usuário só (`hefesto-dualsense4unix.service`): o `Daemon` de `daemon/lifecycle.py` liga os
subsistemas de `daemon/subsystems/` e lê os controles. Ele não abre o nó do controle sozinho: pede ao broker, um serviço
do sistema (`hefesto-hidraw-broker`, em `broker/hidraw_broker.py`), que confere se o nó é de um controle
(`validate_physical_node`) e se quem pede está na sessão, abre o nó e devolve o descritor pelo socket
`/run/hefesto-hidraw-broker/broker.sock`; o lado do serviço é o `integrations/hidraw_broker_client.py`.

A janela (`app/ipc_bridge.py`) e a linha de comando (`IpcClient`, em `cli/ipc_client.py`) falam com o serviço por um
socket de usuário, o `ipc_socket_path` de `utils/xdg_paths.py`, em `$XDG_RUNTIME_DIR/hefesto-dualsense4unix/`. Quem
atende é o `IpcServer` de `daemon/ipc_server.py`; os pedidos estão em `daemon/ipc_handlers.py` e descritos em
[o protocolo do socket](../docs/protocol/ipc-unix-socket.md).

O controle que o jogo vê nasce no `make_virtual_pad` de `integrations/virtual_pad.py`, um por controle físico: no modo
DualSense é um DualSense pelo `uhid` (`integrations/uhid_gamepad.py`), e no modo Xbox um controle Xbox pelo `uinput`
(`integrations/uinput_gamepad.py`); o `quer_uhid` decide qual.

Para ir mais fundo: [o BlueZ corrigido](../docs/usage/receita-backport-bluez.md),
[o PipeWire corrigido](../docs/usage/receita-backport-pipewire.md),
[o portal do COSMIC corrigido](../docs/usage/receita-backport-portal-cosmic.md),
[a troca da chave que assina](../docs/usage/troca-da-chave.md), [as métricas](../docs/usage/metrics.md) e
[a primeira extensão](../docs/usage/criar-extensao.md).

## Pôr ou trocar uma biblioteca

São três arquivos, e cada um responde uma pergunta:

| arquivo | o que diz |
| --- | --- |
| `pyproject.toml` | o que o projeto pede, com o piso e, quando a versão nova quebra, o teto |
| `constraints.txt` | o piso que a segurança exige |
| `travas-python.txt` | a versão exata que se instala; é o «requirements» do projeto |

1. Escreva o pedido no `pyproject.toml` e a versão exata no `travas-python.txt`.
2. Uma biblioteca que se compila na máquina, como o PyGObject, leva teto: a versão nova pode pedir um pacote que o
   sistema não tem. Suba o teto junto com o pacote que o `scripts/dev_bootstrap.sh` confere.
3. Prove numa pasta limpa, porque a sua `.venv` já tem tudo e esconde a falta:
   `git clone . /tmp/limpo && bash /tmp/limpo/scripts/dev_bootstrap.sh --with-tray`.

O `install.sh` e o `scripts/dev_bootstrap.sh` instalam as versões do `travas-python.txt`.

## Testar uma mudança em cinco minutos

1. Ache o teste da área: `grep -rl "<nome do módulo>" tests/unit | head`.
2. Rode só ele: `bash scripts/rodar-a-suite.sh tests/unit/<arquivo>`.
3. Se mexeu na tela: `.venv/bin/python -m hefesto_dualsense4unix.interface.gerar` e `HEFESTO_NA_TELA=1 ./run.sh --dev`.

## Antes do pull request

```bash
bash scripts/portoes.sh        # formato, tipos, empacotamento e dados pessoais
bash scripts/rodar-a-suite.sh --tudo  # a suíte inteira (sem arquivo e sem --tudo, nada roda); teste novo não a leva além de 20 minutos de processamento
```

No pull request rodam só o `enxuto`, a revisão das dependências e o rótulo da área; os dois comandos acima rodam na sua
máquina antes de pedir revisão. O `scripts/enxuto.py`, no commit e no pull request, tira sozinho o comentário, a
docstring e o arquivo de lixo, sem mudar o programa, e avisa de arquivo repetido, de teste que só confere texto e de
peso demais; quando havia o que tirar, o robô faz um commit no pull request (rode `git pull`). Nos outros repositórios
do time, o gancho se liga uma vez: `python3 scripts/enxuto.py ligar ../Forja ../hefesto-mod-itch`.

## As dez regras

O que vale para toda mudança, na ordem de importância; o que é cada uma, o porquê e como se confere estão em [REGRAS.md](../docs/REGRAS.md).

1. Cure na origem
2. Decida para todo controle, toda conexão e todo modo
3. Faça o aparelho obedecer à tela
4. Ponha e tire do sistema só pelo instalador
5. Ensine o sistema em vez de brigar com ele
6. Sirva a qualquer pessoa em qualquer PC
7. Mantenha uma fonte só
8. Faça o teste morder
9. Não pese o PC de quem usa
10. Encolha sem perder função

## Ao escrever

- Português do Brasil com acentuação em código, texto e commit; `tipo(escopo): o que muda`.
- Código sem comentário nem docstring: o nome diz o que faz.
- Teste é para comportamento que quebra o uso de alguém, e reprova quando a correção é arrancada. Teste que confere texto,
  nome de arquivo ou onde uma linha mora não entra.
- Uma página, uma tabela, um documento: nada em cópia.
- Nunca o endereço de um controle de verdade, número de série, nome de pessoa ou caminho da sua máquina. Em teste, só as
  faixas fictícias `aa:bb:cc`, `02:fe:` e `e8:47:3a`.
- Nunca `sudo ./install.sh`: ele pede a senha quando precisa.
