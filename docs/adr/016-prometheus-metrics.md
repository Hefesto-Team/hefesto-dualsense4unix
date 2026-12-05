# ADR-016 — Endpoint de métricas Prometheus

**Status:** aceito
**Data:** 2026-04-22
**Sprint:** FEAT-METRICS-01

---

## Contexto

O daemon Hefesto não expunha dados quantitativos de saúde. Para diagnosticar
lentidão, alta carga de CPU ou perda de pacotes UDP, o usuário precisava
cruzar `top`/`htop` com logs estruturados manualmente. Sem métrica de poll
tick ou latência de loop, é impossível distinguir "controle lento por USB" de
"controle lento por daemon sobrecarregado".

Meta-regra 9.4 do projeto: "sistema adaptativo sem métrica de saúde é
bomba-relógio".

---

## Decisão

Implementar um servidor HTTP minimalista em `127.0.0.1:<metrics_port>/metrics`
que serializa contadores e gauges do `StateStore` no formato
**Prometheus text exposition 0.0.4** (text/plain, sem dep externa).

Características principais:

- Bind exclusivo em `127.0.0.1` — scraping remoto exige reverse proxy.
- Padrão desligado (`metrics_enabled=False`). Opt-in via config ou env.
- Porta padrão: `9090` (`metrics_port` em `DaemonConfig`).
- Se a porta estiver ocupada, o subsystem vira no-op (loga warning, daemon continua).
- Não depende de `prometheus_client`: o texto do formato é escrito pelo próprio subsystem.

---

## Esquema de métricas

### Contadores (sempre crescentes)

| Métrica | Labels | Origem no StateStore |
|---|---|---|
| `hefesto_poll_ticks_total` | — | `poll.tick` |
| `hefesto_ipc_requests_total` | `method`, `status` | `ipc.<method>.<status>` |
| `hefesto_udp_packets_total` | `result` | `udp.accepted`, `udp.rate_limited` |
| `hefesto_events_dispatched_total` | `topic` | `event.<topic>` |
| `hefesto_button_down_emitted_total` | — | `button.down.emitted` |
| `hefesto_button_up_emitted_total` | — | `button.up.emitted` |

### Gauges (valor instantâneo)

| Métrica | Labels | Origem |
|---|---|---|
| `hefesto_controller_connected` | `transport` | `StateStore.snapshot().controller is not None` |
| `hefesto_battery_pct` | — | `StateStore.last_battery_pct` |

---

## Convenção de nomes

- Prefixo obrigatório: `hefesto_`.
- Sufixo de unidade (quando aplicável): `_total` para counters, `_seconds`, `_pct`.
- Labels em snake_case ASCII; valores em lowercase.
- Chaves de contador no StateStore seguem o padrão `<subsistema>.<campo>`:
  - `poll.tick`, `button.down.emitted`, `udp.accepted`, `ipc.daemon.status.ok`.
  - Para IPC: `ipc.<method>.<status>` onde `status` é o último segmento e
    `method` é tudo entre o prefixo e o status. Ex.: `ipc.daemon.status.ok`
    → `method="daemon.status"`, `status="ok"`.

---

## Arquitetura

```
DaemonConfig
  metrics_enabled: bool = False
  metrics_port:    int  = 9090

MetricsSubsystem (subsystems/metrics.py)
  is_enabled(config) → config.metrics_enabled
  start(ctx)         → sobe TCPServer em thread daemon em 127.0.0.1:port
  stop()             → server.shutdown() + thread.join(3s) — idempotente

MetricsCollector
  collect()          → lê StateStore.snapshot() → serializa texto Prometheus
  (instanciada dentro de start(); injetada no handler via closure)

_make_handler(collector)
  → classe _MetricsHandler(BaseHTTPRequestHandler)
  → do_GET: "/metrics" → 200 text/plain; outros → 404
  → log_message() silenciado (sem poluir structlog)
```

---

## Alternativas consideradas

### Usar `prometheus_client`

**Rejeitada para dep obrigatória.** A biblioteca adiciona ~800 KB e threads
internas que duplicariam o servidor HTTP. Para o nível V1, a serialização manual
é suficiente e evita uma dep nova no core. O extra opcional que a oferecia saiu em
22/10/2026 (a nota de verificação no fim).

### Expor via socket Unix (não HTTP)

Rejeitada. Prometheus scraper padrão faz HTTP. Socket Unix exigiria exporter
intermediário.

### Bind em `0.0.0.0`

Rejeitada. Porta de métricas em rede local sem autenticação é superfície de
ataque desnecessária. Reverse proxy (nginx, caddy) é o caminho para scraping remoto.

---

## Consequências

**Positivas:**
- Diagnóstico quantitativo de poll rate, latência e tráfego IPC/UDP.
- Compatível com Prometheus + Grafana sem instalação de agent extra.
- Zero dep nova obrigatória.

**Negativas / limitações:**
- Sem histograma de latência por tick (poll_duration_seconds). Previsto para V2.1.
- Sem autenticação no endpoint. Mitigado pelo bind localhost-only.
- Porta 9090 colide com Prometheus server padrão. Documentado em `docs/usage/metrics.md`.

---

## Referências

- [Prometheus text exposition format 0.0.4](https://prometheus.io/docs/instrumenting/exposition_formats/)
- `src/hefesto_dualsense4unix/daemon/subsystems/metrics.py`
- `docs/usage/metrics.md`
- Sprint FEAT-METRICS-01

## Nota de verificação — 2026-07-25

A decisão diz "opt-in via config ou env". **Nenhuma das duas existe.** Não há
variável de ambiente de métricas no código (`HEFESTO_DUALSENSE4UNIX_METRICS`
tem zero ocorrências em `src/`), e o daemon não lê arquivo de configuração. O
`DaemonConfig` é construído com três parâmetros (`poll_hz`, `auto_reconnect`,
`ps_long_press_ms`), então `metrics_enabled` fica preso no default `False`. O
`MetricsSubsystem` só é instanciado na sequência de start, e o `reload_config`
não o reinicia — logo nem o `daemon.reload` via IPC liga o endpoint num daemon
já rodando.

> **Dois números desta nota caducaram, e os dois ficam aqui porque medição
> datada não se apaga.**
>
> 1. **A contagem de parâmetros** caducou quatro dias depois — hoje são quatro
>    parâmetros. Ver as notas de 2026-08-01, de 2026-10-16 e de 2026-11-29, abaixo. (A frase
>    "quatro parâmetros" é literal de propósito: `test_doc_verdade_02_contagens_derivadas`
>    a procura inteira, e quebrá-la em duas linhas já derrubou o portão uma vez.)
> 2. **O "zero ocorrências em `src/`"** caducou em 01/08/2026, quando as duas
>    variáveis nasceram. Medido em 03/10/2026:
>    `grep -rn HEFESTO_DUALSENSE4UNIX_METRICS src/` devolve **duas** linhas,
>    em `daemon/subsystems/metrics.py` e em `cli/cmd_metrics.py` (a frase do
>    verbo `ligar`). Ver a nota de 2026-08-22, no fim.

Consequência prática: hoje o endpoint só sobe mexendo no código. O item
"histograma de latência por tick, previsto para V2.1" também não foi feito, e
não há trabalho em andamento. Detalhe em `docs/usage/metrics.md`.

## Nota de verificação — 2026-08-01

Corrige um número da nota anterior, e só ele. O veredito de 25/07 continua de
pé: não há chave de usuário para as métricas, e subir o endpoint exige mexer no
código.

O `DaemonConfig` é construído em `daemon/main.py` com seis parâmetros:
`poll_hz`, `auto_reconnect`, `ps_long_press_ms`, `keyboard_emulation_enabled`
(29/07, EMULACAO-NO-JOGO-01, lido de `HEFESTO_DUALSENSE4UNIX_KEYBOARD_EMULATION`),
`plugins_enabled` (02/10/2026, lido do `plugins.flag` que o
`hefesto-dualsense4unix plugin ligar` grava) e `metrics_enabled` (03/10/2026, lido
do `metrics.flag` que o `hefesto-dualsense4unix metrics ligar` grava).

Vale registrar por que o erro passou: esta ADR, o `README.md` e o
`docs/usage/metrics.md` são as três páginas **mais honestas** do projeto, e
erram por serem específicas. Uma frase que diz "três, e são estas" envelhece no
dia em que nasce a quarta; uma frase vaga nunca envelhece porque nunca afirmou
nada. A cura não é voltar a ser vago — é o teste que conta os parâmetros no
código e cobra o mesmo número aqui
(`tests/unit/test_doc_verdade_02_contagens_derivadas.py`).

## Nota de verificação — 2026-08-22

**O veredito de 25/07, repetido na nota de 01/08, caducou no mesmo dia em que
aquela nota foi escrita.** As métricas ganharam chave de usuário em 01/08/2026
(commit `f344a8e`, PROMESSA-NÃO-CUMPRIDA-01/C1), e são duas variáveis de
ambiente, não uma:

- `HEFESTO_DUALSENSE4UNIX_METRICS_ENABLED=1` liga o endpoint. Só o valor `"1"`
  liga — mesma gramática dos plugins, de propósito.
- `HEFESTO_DUALSENSE4UNIX_METRICS_PORT` escolhe a porta e vence o `metrics_port`
  do `DaemonConfig`. Valor inválido ou fora de 1–65535 loga
  `variavel_numerica_ilegivel` / `variavel_numerica_fora_da_faixa` (o leitor único
  `utils/numero_do_ambiente.py`, desde 26/11/2026) e cai na porta da config, sem
  derrubar o daemon.

Conferido rodando em 22/08/2026: `MetricsSubsystem.is_enabled(DaemonConfig())`
devolve `True` com a variável em `1`, `False` com a variável em `true` e `False` sem
a variável; `_porta_efetiva(9090)` devolve `19199` com a variável de porta em `19199`,
e `9090` com a variável em `abc` ou `70000`.

**O número que a nota de 25/07 errou, medido:**
`grep -rn HEFESTO_DUALSENSE4UNIX_METRICS src/` devolve **duas** linhas: a
constante `ENV_METRICS_PORT`, em `daemon/subsystems/metrics.py`, e a frase do
verbo `ligar`, em `cli/cmd_metrics.py` (a `ENV_METRICS_ENABLED` saiu em
03/10/2026). Era zero em 25/07, e foi por isso que aquela nota disse zero.

**Duas metades do veredito antigo continuam de pé, e é por essas duas metades que esta nota
não é uma absolvição:**

1. **Não existe botão.** Nada na árvore escreve as variáveis: nem o
   `install.sh`, nem a unit systemd, nem a janela: nenhum `.service` de
   `assets/` tem `Environment=` com as variáveis, e `install.sh` não menciona
   `METRICS`. Fora de `src/` as variáveis só aparecem onde ninguém as exporta —
   documentação, testes e o `%changelog` do pacote Fedora. Quem quiser métricas
   exporta a variável à mão ou põe `Environment=` na unit.
2. **Ligar exige reiniciar o daemon.** O `reload_config` não tem uma linha
   sobre `metrics`; o `MetricsSubsystem` só é instanciado na subida. O
   `daemon.reload` via IPC não sobe o endpoint num daemon já rodando.

O `README.md` e o `docs/usage/metrics.md` foram corrigidos na mesma leva — lá o
fato errado foi substituído; aqui, por ser decisão datada, ele fica com esta
nota ao lado.

**E cada frase acima virou portão**, porque a lição de 25/07 é que confissão
específica envelhece calada: `tests/unit/test_metricas_a_doc_nao_mente.py`
deriva do código as duas chaves, o corpo do `reload_config`, a ausência de
`METRICS` em `assets/*.service` e no `install.sh`, os oito nomes de métrica e o
comportamento do `is_enabled`/`_porta_efetiva` — e reprova a página que
divergir. Nenhuma das seis afirmações desta nota pode caducar em silêncio.

## Nota de verificação — 2026-10-03

**A chave `HEFESTO_DUALSENSE4UNIX_METRICS_ENABLED` saiu, e a primeira metade do
veredito de 22/08 foi curada.** Nada escrevia a variável, e `systemctl --user
set-environment` não sobrevive ao fim da sessão. A mão agora é um verbo:
`hefesto-dualsense4unix metrics ligar` grava `metrics.flag` na pasta de
configuração, e `daemon/main.py` o lê na subida
(`metrics_enabled=session.load_metrics_enabled()`). Só
`HEFESTO_DUALSENSE4UNIX_METRICS_PORT` segue como variável, porque é parâmetro e
não interruptor. A segunda metade continua de pé: ligar exige reiniciar o daemon.
A régua é `tests/unit/test_as_metricas_ligam_pela_mao.py`.

## Nota de verificação — 2026-10-16

**A contagem de 01/08 caiu de seis para cinco parâmetros.** O `auto_reconnect` saiu
do `DaemonConfig` e de `run_daemon` junto com `reconnect_backoff_sec`: nenhum código
lia os dois campos desde que o `reconnect_loop` virou o dono único da reconexão. Hoje
o `DaemonConfig` é construído em `daemon/main.py` com cinco parâmetros: `poll_hz`,
`ps_long_press_ms`, `keyboard_emulation_enabled`, `plugins_enabled` e
`metrics_enabled`. A nota de 01/08 fica como estava, porque o número era esse naquele
dia; a régua é a mesma
(`tests/unit/test_doc_verdade_02_contagens_derivadas.py`).

## Nota de verificação — 2026-10-22

**O extra opcional `[metrics]` saiu do `pyproject.toml`.** Ele trazia o
`prometheus-client`, que nenhum arquivo de `src/` nem de `scripts/` importava: o
endpoint sempre escreveu o formato sem a biblioteca, como esta ADR decidiu. Quem
quiser a biblioteca oficial a instala à parte; o daemon não muda.

## Nota de verificação — 2026-11-29

**A contagem de 16/10 caiu de cinco para quatro parâmetros.** O `ps_long_press_ms` saiu do
`DaemonConfig`, do `daemon.reload` e do ambiente: o gesto do PS segurado por tempo
curto nunca teve lugar na tela e o PS segurado por 10 s já desliga aquele controle. Hoje o
`DaemonConfig` é construído em `daemon/main.py` com quatro parâmetros: `poll_hz`,
`keyboard_emulation_enabled`, `plugins_enabled` e `metrics_enabled`. A nota de 16/10 fica
como estava, porque o número era esse naquele dia.

Nota de 05/12/2026: o «PS segurado por 10 s já desliga aquele controle» desta nota não se
confirmou no aparelho. Medido em 21/11/2026, pelo Bluetooth o próprio controle encerra a conexão
de 5,04 a 5,06 s depois do aperto, e o prazo de 10 s do Hefesto vence com o controle já fora
(O-PS-SEGURADO-PELO-RADIO-FICA-COM-O-DESLIGAR-DO-PROPRIO-CONTROLE-01).
