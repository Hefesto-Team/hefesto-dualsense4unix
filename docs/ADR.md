# Decisões registradas

Uma decisão por bloco, curta: o que se decidiu, por quê e o que a cumpre. Só entram as que o código ainda segue.
Quem contribui de fora não precisa escrever aqui: a ADR é pedida só de quem mantém, quando cria uma regra nova.

## Regras da conferência

A tabela `docs/data/conferencia.csv` é a lista do que se confere. Cada linha dela aponta, na coluna `adr`, para um
registro desta seção. `python3 scripts/conferir.py --registro` reprova a linha sem registro.

### Regra nova entra com registro e robô

**Registro:** `regra-nova-com-registro-e-robo` · 24/12/2026

- **Decisão:** regra nova entra com três coisas: um bloco aqui, uma linha em `docs/data/conferencia.csv` e um roteiro
  que a corrige sozinho. Sem roteiro que corrija, o destino da linha é `avisa`.
- **Por quê:** regra que só recusa transfere o custo para quem chega; regra que só existe em texto se perde.
- **Quem cumpre:** `scripts/conferir.py --registro` (a linha `registro` da tabela).

### A conferência não recusa quem chega por regra pequena

**Registro:** `conferencia-para-quem-chega` · 24/12/2026

- **Decisão:** cada regra tem um destino: `conserta` (o comando corrige), `avisa` (aparece, não impede), `sai` (não vale
  para quem chega) ou `trava`. Só trava o que é teste, pacote, segurança, segredo ou dado pessoal. A lista tem uma
  fonte, lida pelo comando `scripts/conferir.py` e pelos ganchos.
- **Por quê:** três pull requests de fora só entraram depois de correções à mão de formato, acento e arquivo gerado.
- **Quem cumpre:** `scripts/conferir.py`; a coluna `trava_por` da tabela, conferida pelo `--registro`.

### No GitHub, o pull request roda só o enxuto

**Registro:** `pull-request-so-com-o-enxuto` · 30/12/2026

- **Decisão:** no GitHub, o pull request roda só o `enxuto`. A conferência inteira roda na máquina de quem mantém,
  antes da entrada, e no GitHub só na tag `v*`, à mão e na corrida da semana; a cada entrada no `dev`, só com a
  variável `ENTRADA_NO_PUSH` ligada. Não há fila de merge, robô que grave conserto nem revisão de biblioteca no pull
  request.
- **Por quê:** a conferência de casa é a que aprova; a do GitHub repetia o trabalho a cada envio e segurava a entrada.
- **Quem cumpre:** `test_o_pull_request_no_github_roda_so_o_enxuto_e_nenhuma_fila_de_merge`, em
  `tests/unit/test_portao_processo.py`.

### Código sem comentário

**Registro:** `codigo-sem-comentario` · 12/12/2026

- **Decisão:** código não leva comentário nem docstring, só diretivas. Quem escreve não precisa tirar.
- **Por quê:** comentário envelhece longe do código; o nome e o teste dizem o que o código faz.
- **Quem cumpre:** `scripts/enxuto.py`, no commit e no pull request.

### Português com acento, sem emoji

**Registro:** `acentuacao-e-glifos` · 22/04/2026 (antiga ADR-011)

- **Decisão:** código, texto e commit em português do Brasil com acentuação. Sinais de estado e caixas de desenho
  valem; emoji gráfico, não.
- **Por quê:** o produto é de acessibilidade, e leitor de tela lê emoji em voz alta.
- **Quem cumpre:** `scripts/validar-acentuacao.py --gravar` e `scripts/validar-glifos.py --gravar`.

### Dado pessoal fica fora

**Registro:** `dado-pessoal-fica-fora` · 30/10/2026

- **Decisão:** nada versionado traz nome de pessoa, caminho de máquina, endereço de controle de verdade, número de
  série ou termo das listas guardadas em segredo. Endereço de teste usa as faixas de mentira.
- **Por quê:** o repositório é público, e a história do git não esquece.
- **Quem cumpre:** os portões `anonimato`, `endereco-de-radio`, `numero-de-serie`, `biblioteca-pessoal`,
  `vocabulario-vedado` e `autoria`. Estes travam; as listas em segredo só o GitHub tem.

### Só pessoa assina

**Registro:** `so-pessoa-assina` · 28/11/2026

- **Decisão:** a mensagem de commit não credita ferramenta. Quem contribui aparece pelo nome público do GitHub e pelo
  endereço `noreply`, nunca pelo e-mail pessoal.
- **Por quê:** o crédito é de quem responde pela mudança, e e-mail em repositório público vira alvo de spam.
- **Quem cumpre:** o gancho `commit-msg` tira a linha; `scripts/ci/robo.py` propõe a linha do `.mailmap`;
  `scripts/ci/creditos.py` gera a lista.

### As dez regras

**Registro:** `as-dez-regras` · 01/12/2026

- **Decisão:** as dez regras de `docs/REGRAS.md` entram na conferência pelo caminho que a mudança toca: a tabela liga
  caminho, regra e conferência. As regras 1 e 8 viram pergunta curta a quem revisa, só quando o pull request corrige
  defeito ou mexe em teste.
- **Por quê:** regra de julgamento não se confere por roteiro, mas se lembra na hora certa.
- **Quem cumpre:** as linhas `regra-1` a `regra-9` da tabela, mostradas pelo `scripts/conferir.py`.

### O Trípode é o controle de teste

**Registro:** `o-tripode-e-o-controle-de-teste` · 28/12/2026

- **Decisão:** o Trípode é o controle de teste do produto: um DualSense que não existe e se comporta como o de
  verdade. Toda feature do controle tem uma linha em `docs/data/mapa-da-bancada.csv` com um de três estados: falta,
  pronto ou fiel. Só é fiel a que foi conferida contra o aparelho, com a data, o instrumento, o firmware do controle
  e o kernel; mudou um deles, volta a pronto. O Trípode entra no produto que se instala sem a máquina virtual: a
  página, o catálogo com os recibos, o doutor, o repetidor e o comando. Nenhum controle de teste nasce no computador
  de quem usa; isso é fase seguinte, com desenho próprio.
- **Por quê:** o aparelho físico e o tempo de quem o tem são o gargalo: em 28/12/2026, 114 sprints esperavam o teste
  no aparelho.
- **Quem cumpre:** `python3 scripts/bancada/mapa.py conferir` (a linha `mapa-da-bancada` da tabela).

### Cura de defeito sobe com o recibo do cenário

**Registro:** `cura-com-recibo-do-cenario` · 28/12/2026

- **Decisão:** a mudança que cura um defeito sobe com o recibo de um cenário do Trípode: vermelho sem a cura, verde
  com ela, gravado em `docs/data/recibos-da-bancada.csv`. O cenário fica de guarda: mudança posterior que o alcança
  roda de novo. No computador de quem usa, a atualização só lê o próprio estado por dez minutos e volta sozinha à
  versão anterior se piorou.
- **Por quê:** em 28/12/2026 havia 237 cenários e nenhuma corrida gravada; uma causa dita sem reprodução já levou a
  cura errada.
- **Quem cumpre:** «avisa» (a linha `recibo-do-cenario` da tabela), até o passo do envio que recusa a cura sem recibo
  existir.

## Decisões do produto que o código segue

Vieram das ADRs de antes de 12/12/2026, enxutas. O número antigo fica entre parênteses.

| decisão | por quê | onde se vê |
| --- | --- | --- |
| Seis camadas falam com o aparelho; o `pydualsense` é uma delas (001, 020) | cada transporte e cada modo pede um caminho próprio | `src/hefesto_dualsense4unix/core/` |
| A TUI é feita com Textual (002) | roda sem janela, por SSH | `src/hefesto_dualsense4unix/tui/` |
| UDP em `127.0.0.1:6969`, no formato do DSX (003) | mods feitos para o DSX funcionam sem mudança | `src/hefesto_dualsense4unix/daemon/udp_server.py` |
| O serviço é uma unidade `systemd --user` (004) | sobe com a sessão, sem raiz | `assets/hefesto-dualsense4unix.service` |
| O perfil é JSON com `version: 1` (005) | o arquivo de hoje abre amanhã | `src/hefesto_dualsense4unix/profiles/schema.py` |
| A janela ativa vem de um backend por ambiente: Xlib, COSMIC (006, 014) | Wayland não tem um jeito só | `src/hefesto_dualsense4unix/integrations/window_backends/` |
| Só distribuições com `systemd-logind` (009) | a permissão do controle vem do login | `install.sh` |
| O socket do IPC testa se há serviço vivo antes de assumir o caminho (010) | dois serviços não disputam o socket | `src/hefesto_dualsense4unix/daemon/ipc_server.py` |
| A suspensão do USB sai só para o controle (013) | o controle caía no meio do jogo | `assets/72-ps5-controller-autosuspend.rules` |
| O serviço é dividido em subsistemas (015) | cada parte liga, desliga e se testa sozinha | `src/hefesto_dualsense4unix/daemon/subsystems/` |
| As métricas saem num endereço local, desligadas de fábrica (016) | medir sem abrir porta para fora | `src/hefesto_dualsense4unix/daemon/subsystems/metrics.py` |
| Extensão é uma pasta com `hefesto-mod.json` e roda em processo à parte (021, no lugar da 017) | extensão que cai não derruba o serviço | `src/hefesto_dualsense4unix/mods/` |
| UDP em `127.0.0.1:26760`, no protocolo DSU, ligado de fábrica (022) | emuladores leem o movimento sem configuração | `src/hefesto_dualsense4unix/daemon/servidor_dsu.py` |
| O controle USB virtual usa um `usb_f_hid` próprio, por DKMS (023) | o do kernel não entrega o que o jogo lê | `src/hefesto_dualsense4unix/integrations/pad_usb.py` |
| O controle de teste é o Trípode, e o catálogo dele é o mapa da bancada (28/12/2026) | o defeito se reproduz e se cura sem o aparelho físico | `scripts/bancada/`, `docs/data/mapa-da-bancada.csv` |

## Modelo

```
### <A regra, numa frase>

**Registro:** `<id-em-minusculas>` · <dia/mês/ano>

- **Decisão:** <o que vale>
- **Por quê:** <o que se mediu ou o que quebrou>
- **Quem cumpre:** <o roteiro que corrige, ou «avisa»>
```
