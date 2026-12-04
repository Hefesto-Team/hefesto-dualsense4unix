"""O portão da PROMESSA SEM CAMINHO — ``A-CASA-SABE-E-O-PRODUTO-NAO-FAZ-01``."""
from __future__ import annotations

import ast
import contextlib
import functools
import re
import shutil
import textwrap
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import pytest

_RAIZ = Path(__file__).resolve().parents[2]
_SRC = _RAIZ / "src" / "hefesto_dualsense4unix"

_PONTOS_DE_ENTRADA: dict[str, tuple[str, str, str]] = {
    "cli/app.py": (
        "pyproject.toml",
        'hefesto-dualsense4unix = "hefesto_dualsense4unix.cli.app:main"',
        "console_script da CLI; é também o ExecStart da unit do daemon "
        "(`assets/hefesto-dualsense4unix.service:39` (`ExecStart`), `daemon start --foreground`)",
    ),
    "__main__.py": (
        "src/hefesto_dualsense4unix/__main__.py",
        "from hefesto_dualsense4unix.cli.app import main",
        "`python -m hefesto_dualsense4unix` — a boca que não passa pelo wheel",
    ),
    "broker/hidraw_broker.py": (
        "scripts/lib/camada_de_maquina.sh",
        "src/hefesto_dualsense4unix/broker/hidraw_broker.py",
        "ENDEREÇO CORRIGIDO em 31/08/2026, e quem mandou corrigir foi esta "
        "própria régua: a fonte era `install.sh` e o commit 304b5f39 do mesmo "
        "dia (*a camada de máquina ganha casa própria*) mudou a boca de lugar "
        "— as dez curas de HOST saíram do instalador e viraram "
        "`scripts/lib/camada_de_maquina.sh`, que o `install.sh:1189` (`camada_de_maquina`) passa a "
        "carregar com `source`. O `install_broker_host` de lá "
        "(`install_broker_host` em `scripts/lib/camada_de_maquina.sh:242`) é quem "
        "COPIA o arquivo para /usr/local/lib/hefesto-dualsense4unix/ com "
        "`sudo install -Dm755`, e o ExecStart continua sendo "
        "`assets/systemd/hefesto-hidraw-broker.service:34` (`ExecStart`). O .deb "
        "(`hidraw_broker` em `scripts/build_deb.sh:221`) e o flatpak fazem o mesmo por conta "
        "própria. A boca não morreu; mudou de arquivo, que é exatamente o "
        "caso que esta régua manda CONFERIR em vez de apagar",
    ),
    "integrations/sentinela_do_wrapper.py": (
        "install.sh",
        "src/hefesto_dualsense4unix/integrations/sentinela_do_wrapper.py",
        "`install.sh:4153` (`SENTINELA_PY`) substitui __SENTINELA__ na unit, cujo ExecStart é "
        "`python3 __SENTINELA__ --reparar` "
        "(`__SENTINELA__` em `assets/hefesto-steam-input-guard.service:42`); o "
        "`scripts/doctor.sh:1723` (`check_sentinela_wrapper`, --censo) também o roda",
    ),
    "integrations/steam_input_ponte.py": (
        "scripts/disable_steam_input.sh",
        "integrations/steam_input_ponte.py",
        "roda como `python3 ${PONTE_PY} --ligar` em "
        "`scripts/disable_steam_input.sh:212` (`ligar`) e "
        "`scripts/disable_steam_input.sh:220` (`desligar`), e esse roteiro é "
        "o ExecStart "
        "de `assets/hefesto-steam-input-guard.service:27` (`__SCRIPT__`), que o "
        "`install.sh:4152` (`__SCRIPT__`) troca pelo caminho dele",
    ),
    "integrations/steam_launch_options.py": (
        "install.sh",
        "src/hefesto_dualsense4unix/integrations/steam_launch_options.py",
        "`install.sh:4184` (`LAUNCH_MIGRATE_PY`) o roda com `--migrate`; "
        "`uninstall.sh:1903` (`LAUNCH_STRIP_PY`) o roda para tirar o wrapper; "
        "`scripts/doctor.sh:1927` (`steam_launch_options`) o publica como cura",
    ),
    "integrations/proton_pin.py": (
        "install.sh",
        "src/hefesto_dualsense4unix/integrations/proton_pin.py",
        "`install.sh:4048` (`PROTON_PIN_PY`, com `--ensure`) e "
        "`uninstall.sh:1831` (`PROTON_PIN_PY`) o rodam; "
        "`scripts/doctor.sh:4032` (`check_proton_pin`, --report) também",
    ),
    "integrations/opcoes_por_jogo.py": (
        "install.sh",
        "src/hefesto_dualsense4unix/integrations/opcoes_por_jogo.py",
        "`install.sh:4140` (`OPCOES_POR_JOGO_PY`) substitui __OPCOES_POR_JOGO__ na unit, cujo "
        "ExecStart "
        "é `python3 __OPCOES_POR_JOGO__ --aplicar` "
        "(`__OPCOES_POR_JOGO__` em `assets/hefesto-steam-input-guard.service:68`) — o mesmo "
        "caminho dos "
        "irmãos __SENTINELA__ e __PROTON_PIN__, que rodam na mesma unit",
    ),
    "integrations/audio_ks_dualsense.py": (
        "install.sh",
        "src/hefesto_dualsense4unix/integrations/audio_ks_dualsense.py",
        "`install.sh:3342` (`AUDIO_KS_TARGET`) o copia para ~/.local/share/hefesto-dualsense4unix/"
        "bin/hefesto-audio-ks, e o "
        "`assets/hefesto-launch.sh:596` (`curar_audio_ks`) o roda a cada jogo lançado; "
        "`uninstall.sh:1953-1954` (`AUDIO_KS_PY`) o "
        "roda com --remover-de-todos",
    ),
    "integrations/exame_da_mesa.py": (
        "scripts/doctor.sh",
        "src/hefesto_dualsense4unix/integrations/exame_da_mesa.py",
        "`scripts/doctor.sh:3973` (`check_exame_da_mesa`) o roda — e o "
        "`install.sh:4308` (`bash`) roda o doctor",
    ),
    "mods/por_dentro_da_caixa.py": (
        "src/hefesto_dualsense4unix/mods/supervisor.py",
        'POR_DENTRO_DA_CAIXA = Path(__file__).with_name("por_dentro_da_caixa.py")',
        "roda por caminho, num processo à parte (`python -I -S por_dentro_da_caixa.py <pid>`): "
        "`src/hefesto_dualsense4unix/mods/supervisor.py:1413` (`mudar_por_dentro_da_caixa`) o "
        "lança com `asyncio.create_subprocess_exec`, e o `main()` dele chama `entrar` e "
        "`refazer_os_links`",
    ),
}

_ROTEIROS_DE_PRODUCAO = ("install.sh", "uninstall.sh", "scripts/lib/camada_de_maquina.sh")

_PILOTO_DA_INTERFACE_NOVA = "src/hefesto_dualsense4unix/interface/hefesto_vivo.py"

_PASTA_DA_PONTE = "src/hefesto_dualsense4unix/interface"

_MODULO_DA_PONTE = _PASTA_DA_PONTE.removeprefix("src/").replace("/", ".")

_CADEIA_DA_INTERFACE_NOVA: tuple[tuple[str, str, str], ...] = (
    (
        "packaging/hefesto-dualsense4unix.desktop",
        "Exec=env HEFESTO_NA_TELA=1 @RAIZ@/run.sh --gui",
        "o `.desktop` do app — o `@RAIZ@` é substituído pelo caminho da "
        "árvore pelo `install.sh`. É o ícone que quem usa clica, e é ele que "
        "declara a tela: o `run.sh` não a declara, e todo instrumento que o "
        "chama continua desviado.",
    ),
    (
        "run.sh",
        'exec python3 "${HERE}/scripts/abrir_interface.py"',
        "o motor: ativa a venv desta árvore, desarma o pixbuf de terminal "
        "empacotado e entrega ao envoltório de identidade. O XWayland só vem "
        "com o opt-in (`HEFESTO_DUALSENSE4UNIX_XWAYLAND=1` ou "
        "`--force-xwayland`), desde a decisão de produto de 19/09/2026. Aqui havia "
        "`python3 -m …app.main`, a janela GTK velha.",
    ),
    (
        "scripts/abrir_interface.py",
        "from hefesto_dualsense4unix.interface import abrir",
        "o calço do `run.sh --gui`: entrega o argv à mesma porta que o console "
        "script `-gui` usa.",
    ),
    (
        "src/hefesto_dualsense4unix/interface/abrir.py",
        'runpy.run_module(piloto, run_name="__main__")',
        "a porta única: veste `prgname`, `program_class` e ícone no PROCESSO e "
        "só então carrega o piloto com `runpy`, sem mudar uma linha dele.",
    ),
)

_LANCADORES: tuple[str, ...] = tuple(
    fonte for fonte, _agulha, _razao in _CADEIA_DA_INTERFACE_NOVA if fonte.endswith(".py")
)

_HEREDOC_PYTHON = re.compile(
    r"""\bpython3?\b[^\n<]*<<-?\s*(['"]?)([A-Za-z_][A-Za-z0-9_]*)\1\s*$"""
)

_PYTHON_DE_UMA_LINHA = re.compile(r"""\s-c\s+'([^']*\bhefesto_dualsense4unix\b[^']*)'""")

_PORTAS_DE_AMBIENTE: dict[str, tuple[str, ...]] = {
    "install": ("install.sh", "uninstall.sh"),
    "unit": ("assets",),
    "empacotamento": ("packaging", "flatpak"),
    "janela": (
        "src/hefesto_dualsense4unix/app",
        "src/hefesto_dualsense4unix/gui",
    ),
}


_INSTRUMENTO_DE_AMBIENTE: dict[str, str] = {
    "HEFESTO_PROTON_NOME": (
        "30/10/2026 — o contrato que o censo passa ao script da extensão de lançador: "
        "`src/hefesto_dualsense4unix/integrations/censo_dos_lancadores.py:1640` (`nome`); "
        "o produto escreve a chave no ambiente do filho e não "
        "a lê; nenhuma feature se liga pela chave. Viraria promessa se o produto passasse "
        "a ler a chave do próprio ambiente."
    ),
    "HEFESTO_PROTON_PINO": (
        "30/10/2026 — o contrato que o censo passa ao script da extensão de lançador: "
        "`src/hefesto_dualsense4unix/integrations/censo_dos_lancadores.py:1640` (`nome`); "
        "o produto escreve a chave no ambiente do filho e não "
        "a lê; nenhuma feature se liga pela chave. Viraria promessa se o produto passasse "
        "a ler a chave do próprio ambiente."
    ),
    "HEFESTO_PROTON_TARBALL": (
        "30/10/2026 — o contrato que o censo passa ao script da extensão de lançador: "
        "`src/hefesto_dualsense4unix/integrations/censo_dos_lancadores.py:1640` (`nome`); "
        "o produto escreve a chave no ambiente do filho e não "
        "a lê; nenhuma feature se liga pela chave. Viraria promessa se o produto passasse "
        "a ler a chave do próprio ambiente."
    ),
    "HEFESTO_DOCTOR_CONTAGEM": (
        "25/11/2026 — o contrato que o comando `doctor` passa ao `scripts/doctor.sh`: "
        "`src/hefesto_dualsense4unix/cli/cmd_doctor.py:794` (`HEFESTO_DOCTOR_CONTAGEM`); "
        "o script anota as falhas e os avisos no arquivo e cala o veredito dele, para o "
        "comando fechar com uma linha só. O produto escreve a chave no ambiente do filho e "
        "não a lê; nenhuma feature se liga pela chave."
    ),
    "HEFESTO_DONO_DO_P1": (
        "28/10/2026 — a memória do dono do posto do P1 "
        "(`daemon/subsystems/gamepad._arquivo_do_dono_do_p1`), que mora em "
        "`$XDG_RUNTIME_DIR/hefesto-dualsense4unix/dono-do-p1`. O "
        "`tests/conftest.py` a desvia para o lar de mentira de cada teste, "
        "porque o isolamento da suíte não desvia o `XDG_RUNTIME_DIR` e o teste "
        "gravaria o dono na sessão de quem roda. É instrumento e não promessa: o "
        "produto instalado não a lê, nenhum fluxo de quem usa passa por aqui, e "
        "ligá-la não abre feature nenhuma."
    ),
    "HEFESTO_TROCA_NO_FIM_DO_JOGO": (
        "28/10/2026 — a pendência da troca que o install adiou pelo jogo aberto "
        "(`app/actions/troca_no_fim_do_jogo.arquivo_da_troca`, e o "
        "`adiar_para_o_fim_do_jogo` de `scripts/lib/camada_de_maquina.sh`). O "
        "`tests/conftest.py` a desvia para o lar de mentira: sem isso, o tique "
        "do sinal de jogo de um teste colheria a pendência real da sessão de quem roda "
        "e reiniciaria o daemon de verdade. É instrumento e não promessa: o produto "
        "instalado não a lê, e ligá-la não abre feature nenhuma."
    ),
    "HEFESTO_LANCADORES_DE_FABRICA": (
        "17/10/2026 — a pasta dos manifestos dos seis lançadores de fábrica "
        "(`integrations/censo_dos_lancadores.PASTA_DE_FABRICA`). A régua de "
        "`test_os_lancadores_viram_modificacoes` a aponta para uma cópia sem "
        "um dos manifestos, num processo à parte, para provar que tirar a "
        "pasta tira o lançador do censo, da reposição e do desenho. É "
        "instrumento e não promessa: o produto instalado não a lê (os "
        "manifestos moram no pacote), nenhum fluxo de quem usa passa por aqui, e "
        "ligá-la não abre feature nenhuma."
    ),
    "HEFESTO_RADIO_DE_VERDADE": (
        "22/09/2026 — o ESCAPE da guarda do rádio "
        "(`integrations/gesto_de_reconexao._a_suite_esta_rodando`). A guarda nasceu "
        "de um estrago medido: o passo de rádio do «Reconectar controles» "
        "nasceu sem trava e a primeira corrida de 457 testes chamou "
        "`Disconnect` e `Connect` nos QUATRO DualSense da máquina de teste, ao vivo. "
        "Com a suíte no ar o `busctl` deste módulo recusa; "
        "`HEFESTO_RADIO_DE_VERDADE=1` devolve o bus a quem PRECISA medi-lo, e "
        "transfere para quem declarou a responsabilidade pelo rádio da máquina. É "
        "instrumento e não promessa: o produto instalado não lê esta chave, "
        "nenhum fluxo de quem usa passa por aqui, e ligá-la não abre feature nenhuma."
    ),
    "HEFESTO_AVISO_DE_VERDADE": (
        "25/09/2026 — o ESCAPE da guarda do aviso da área de trabalho "
        "(`integrations/desktop_notifications._a_suite_esta_rodando`). A guarda "
        "nasceu de uma foto: três «Teclado na tela aberto pelo L3.» na "
        "tela de quem usava a máquina às 20h18, mandados pela SUÍTE — 22 avisos no lote do teclado "
        "e do hotkey, medidos num barramento de mentira. Com a suíte no ar o "
        "`notify` recusa antes do barramento; `HEFESTO_AVISO_DE_VERDADE=1` "
        "devolve o caminho inteiro ao teste que o declara com o barramento "
        "dublado, e o `tests/conftest.py` a tira do ambiente herdado. É "
        "instrumento e não promessa: fora da suíte a chave não muda nada, nenhum "
        "fluxo de quem usa passa por aqui, e ligá-la não abre feature nenhuma."
    ),
    "HEFESTO_NA_TELA": (
        "04/09/2026 — o ESCAPE da guarda TELA-DO-USUARIO-01/02. Sem ele, a suíte e "
        "os 21 instrumentos de `scripts/` que abrem `Gtk.Window` desviam a "
        "janela para um `Xvfb` próprio, porque a máquina tem UMA tela e uma janela "
        "que nasce na frente de quem usa quebra o trabalho em curso — reportado duas vezes "
        "no mesmo dia. `HEFESTO_NA_TELA=1` devolve a sessão viva para quem "
        "PRECISA ver a janela (depurar um layout com gerenciador de janelas). "
        "É instrumento e não promessa: nenhum fluxo de quem usa passa por aqui, o "
        "produto instalado não lê esta chave, e ligá-la não abre feature "
        "nenhuma — só transfere para quem ligou a responsabilidade pela tela."
    ),
    "HEFESTO_ENSAIO": (
        "Desvia para onde os geradores de página ESCREVEM "
        "(interface/onde.py:_DESVIO). Existe para UMA coisa: deixar um portão "
        "rodar os dez geradores num diretório temporário e comparar o que SAIU "
        "com o que está no disco, sem tocar na árvore de trabalho. O próprio módulo "
        "escreve a razão de ele não agir sozinho: `Ele NÃO tem efeito quando a "
        "variável não está posta, que é sempre — nenhum fluxo de quem usa passa por "
        "aqui, e um desvio que agisse sozinho seria pior que a doença`. Não "
        "abre feature nenhuma; ausente é o caminho de produção. MEDIDO em "
        "01/09/2026."
    ),
    "HEFESTO_SEM_JANELA": (
        "A TRAVA DA TELA DE QUEM USA (interface/janela.py:janela_proibida_na_tela). "
        "Quem a exporta não consegue abrir janela visível nesta máquina: a "
        "`JanelaDaAba` cai para `Gtk.OffscreenWindow` mesmo quando o chamador "
        "pediu janela na tela, e o visor `interface/ver.py` recusa dizendo. "
        "NÃO abre nem fecha feature nenhuma do produto: ausente é o caminho de "
        "produção, e o lançador abre exatamente como sempre. A trava existe "
        "para quem TRABALHA na máquina — uma leva de trabalho, um portão, "
        "um ensaio —, e nasceu de uma foto: com treze frentes em voo, oito "
        "cópias da mesma janela nasceram empilhadas na tela de quem usava, em cima do "
        "que estava sendo feito. O `--oculta` já existia e não bastou porque a "
        "regra vivia no prompt de quem abre, e todo caminho novo nasce sem "
        "a trava. MEDIDO em 02/09/2026."
    ),
    "HEFESTO_BROKER_SOCKET": (
        "Endereço do socket do broker de hidraw. Não é escolha de quem usa: é ponto de "
        "injeção para o teste apontar o cliente a um socket de mentira "
        "(`SOCKET_PATH_ENV` em "
        "`src/hefesto_dualsense4unix/integrations/hidraw_broker_client.py:22`). Em produção o "
        "caminho vem "
        "do XDG. MEDIDO em 12/08/2026."
    ),
    "HEFESTO_CARONA_WRAPPER": (
        "Desliga a carona do wrapper da Steam "
        "(`CARONA_ENV` em `src/hefesto_dualsense4unix/app/actions/carona_do_wrapper.py:179`). "
        "A razão está escrita na seção `O DESLIGADOR, e por que ele existe` do "
        "próprio módulo, em maiúsculas: `Ele NÃO é uma flag de produto — a regra "
        "da casa é toda cura entra no install, sem flag, e em produção a carona "
        "está sempre ligada`. Ausente = LIGADA, e é isolamento de suíte: a suíte "
        "roda na máquina de quem usa e um teste de GUI que chamasse `Salvar` com a "
        "carona ligada varreria o `localconfig.vdf` REAL. Quem a desliga é o "
        "`tests/conftest.py:2168` (`HEFESTO_CARONA_WRAPPER`), em todo teste. MEDIDO em 18/08/2026."
    ),
    "HEFESTO_DUALSENSE4UNIX_ASSETS_DIR": (
        "Onde procurar os arquivos de `assets/` "
        "(`HEFESTO_DUALSENSE4UNIX_ASSETS_DIR` em "
        "`src/hefesto_dualsense4unix/daemon/service_install.py:72`). "
        "Existe para o teste e para a execução a partir do fonte não dependerem "
        "de instalação; em produção o caminho é derivado do pacote. Não abre "
        "feature nenhuma. MEDIDO em 12/08/2026."
    ),
    "HEFESTO_DUALSENSE4UNIX_FAKE": (
        "Sobe o daemon com controle de mentira (`FAKE_ENV_VAR` em "
        "`src/hefesto_dualsense4unix/utils/xdg_paths.py:27`, lida por todo leitor pelo "
        "`fake_mode_enabled`, e `daemon_main` em "
        "`src/hefesto_dualsense4unix/daemon/main.py:128`). É a "
        "chave que permite a suíte inteira rodar sem aparelho na mesa. Ligá-la "
        "em produção seria o defeito, não a cura. MEDIDO em 12/08/2026."
    ),
    "HEFESTO_DUALSENSE4UNIX_FAKE_TRANSPORT": (
        "Diz ao controle de mentira se ele deve fingir cabo ou Bluetooth "
        "(`HEFESTO_DUALSENSE4UNIX_FAKE_TRANSPORT` em "
        "`src/hefesto_dualsense4unix/daemon/main.py:29`). Irmã da chave FAKE e sem sentido fora "
        "do controle de mentira — é "
        "instrumento de ensaio. MEDIDO em 12/08/2026."
    ),
    "HEFESTO_DUALSENSE4UNIX_INIT_TIMEOUT_SEC": (
        "Ajuste fino do tempo de espera da inicialização do backend "
        "(`INIT_TIMEOUT_SEC` em `src/hefesto_dualsense4unix/core/backend_pydualsense.py:631`). "
        "Número de calibração, não "
        "escolha "
        "de quem usa: não há nada na tela que se reconheça como esta chave. "
        "MEDIDO em 12/08/2026."
    ),
    "HEFESTO_DUALSENSE4UNIX_IPC_SOCKET_NAME": (
        "Nome do socket de IPC (`IPC_SOCKET_ENV_VAR` em "
        "`src/hefesto_dualsense4unix/utils/xdg_paths.py:25`). Isola "
        "instâncias "
        "paralelas em teste. "
        "Ninguém a liga como feature. MEDIDO em 12/08/2026."
    ),
    "HEFESTO_DUALSENSE4UNIX_LEDS_ROOT": (
        "Raiz falsa de `/sys/class/leds` (`HEFESTO_DUALSENSE4UNIX_LEDS_ROOT` em "
        "`src/hefesto_dualsense4unix/core/external_leds.py:38` "
        "e `LEDS_ROOT` em `src/hefesto_dualsense4unix/core/sysfs_leds.py:30`). Existe para o teste "
        "ter um sysfs de "
        "mentira "
        "sob si; em produção a raiz é fixa. MEDIDO em 12/08/2026."
    ),
    "HEFESTO_DUALSENSE4UNIX_LOG_FORMAT": (
        "Formato do log (`log_fmt` em `src/hefesto_dualsense4unix/utils/logging_config.py:582`). "
        "Chave de "
        "diagnóstico de "
        "quem lê log, não superfície de produto — não muda o que o aparelho faz. "
        "MEDIDO em 12/08/2026."
    ),
    "HEFESTO_DUALSENSE4UNIX_LOG_LEVEL": (
        "Verbosidade do log (`level_name` em "
        "`src/hefesto_dualsense4unix/utils/logging_config.py:581`). Mesma "
        "família da "
        "anterior: instrumento de quem investiga um defeito, e o caminho "
        "publicado para investigar é o `doctor`, não esta chave. MEDIDO em "
        "12/08/2026."
    ),
    "HEFESTO_DUALSENSE4UNIX_METRICS_PORT": (
        "Porta do servidor de métricas "
        "(`ENV_METRICS_PORT` em `src/hefesto_dualsense4unix/daemon/subsystems/metrics.py:24`). É "
        "parâmetro do instrumento cujo INTERRUPTOR é o verbo `hefesto metrics "
        "ligar` (cli/cmd_metrics.py, que grava o `metrics.flag` lido por "
        "daemon/main.py) — a chave `..._METRICS_ENABLED` saiu em 03/10/2026. "
        "MEDIDO em 12/08/2026."
    ),
    "HEFESTO_DUALSENSE4UNIX_NICE": (
        "Prioridade de escalonamento do processo do daemon "
        "(`nice_level` em `src/hefesto_dualsense4unix/daemon/main.py:117`). "
        "Ajuste de operação, não escolha publicada: a unit é quem decidiria "
        "isso, e decide por outros meios. MEDIDO em 12/08/2026."
    ),
    "HEFESTO_DUALSENSE4UNIX_NO_WINDOW_DETECT": (
        "Desliga a detecção de janela em foco (`HEFESTO_DUALSENSE4UNIX_NO_WINDOW_DETECT` em "
        "`src/hefesto_dualsense4unix/cli/app.py:373`, "
        "`HEFESTO_DUALSENSE4UNIX_NO_WINDOW_DETECT` em "
        "`src/hefesto_dualsense4unix/profiles/autoswitch.py:212`). Existe para o teste do "
        "autoswitch "
        "não "
        "depender de um compositor vivo, e para a CLI poder rodar num shell sem "
        "sessão gráfica. MEDIDO em 12/08/2026."
    ),
    "HEFESTO_DUALSENSE4UNIX_PLUGINS_DIR": (
        "Onde procurar plugins (`env_dir` em "
        "`src/hefesto_dualsense4unix/daemon/subsystems/plugins.py:118`). "
        "Aponta o "
        "carregador a um diretório de mentira no teste; em produção o diretório "
        "é o do XDG. O INTERRUPTOR dos plugins é `..._PLUGINS_ENABLED`, que é "
        "outra chave. MEDIDO em 12/08/2026."
    ),
    "HEFESTO_DUALSENSE4UNIX_PS_TOQUE_CURTO_TETO_MS": (
        "O TETO de duração do toque curto do PS "
        "(integrations/hotkey_daemon.py::_teto_do_toque_curto_do_ambiente). "
        "Calibração de "
        "gesto, afinada por quem mede. Não abre feature nenhuma — o teto já "
        "nasce LIGADO em 700 ms, que é o que separa o toque humano (80-250 ms) "
        "do gesto de religar o controle no rádio (5.038 ms medidos no journal "
        "da máquina de teste). Quem não a define recebe o comportamento certo; `=0` desliga o "
        "teto, que é a escolha de quem quer o comportamento anterior de volta. "
        "MEDIDO em 26/08/2026 (PS-TOQUE-CURTO-01, E1)."
    ),
    "HEFESTO_DUALSENSE4UNIX_REPORT_THROTTLE_SEC": (
        "Intervalo mínimo entre escritas de report de saída "
        "(`HEFESTO_DUALSENSE4UNIX_REPORT_THROTTLE_SEC` em "
        "`src/hefesto_dualsense4unix/core/backend_pydualsense.py:686`). Número de calibração do "
        "transporte, "
        "medido com o aparelho na mão; não é superfície de escolha. MEDIDO em "
        "12/08/2026."
    ),
    "HEFESTO_DUALSENSE4UNIX_RESET_TRAY_WARNING": (
        "Faz o aviso da bandeja ser emitido de novo (`HEFESTO_DUALSENSE4UNIX_RESET_TRAY_WARNING` "
        "em `src/hefesto_dualsense4unix/app/tray.py:294`). "
        "Existe "
        "para reencenar um aviso já visto durante uma medição de tela; o "
        "caminho publicado é apagar o arquivo de estado. MEDIDO em 12/08/2026."
    ),
    "HEFESTO_DUALSENSE4UNIX_SKIP_PRESET_SEED": (
        "Pula a semeadura dos perfis de fábrica "
        "(`SEED_SKIP_ENV_VAR` em `src/hefesto_dualsense4unix/profiles/loader.py:132`). Existe "
        "para o teste começar de um diretório de perfis vazio; em produção a "
        "semeadura é justamente o que se quer. MEDIDO em 12/08/2026."
    ),
    "HEFESTO_RADIO_TRAVA": (
        "23/09/2026, O-DIARIO-DO-RADIO-01 — desvia a trava comum do rádio "
        "(`integrations/diario_do_radio.caminho_da_trava`, e o mesmo nome no "
        "`bt_health_watchdog.sh`). Existe para a régua pôr o watchdog root e o "
        "daemon disputando um arquivo de `tmp_path`, e não a trava de "
        "/run/hefesto-dualsense4unix que segura o watchdog de verdade. O produto "
        "instalado não a escreve: sem a chave, cada lado acha a trava comum sozinho."
    ),
    "HEFESTO_RADIO_DIARIO": (
        "23/09/2026, O-DIARIO-DO-RADIO-01 — desvia o diário comum do rádio de "
        "quem roda como usuário (`integrations/diario_do_radio.caminho_do_diario`). "
        "É o gancho da régua e de quem mede à mão; o produto instalado não o "
        "escreve, e sem ele o diário mora em ~/.local/state, que é o que a "
        "sprint pede. Ligá-lo não abre feature nenhuma."
    ),
    "HEFESTO_PERFIS_DO_SNAP": (
        "29/11/2026, A-STEAM-EM-FLATPAK-OU-SNAP-RECEBE-O-ATALHO-E-O-PROTON-01 — desvia a pasta dos "
        "perfis do AppArmor do snapd que `integrations/steam_em_caixa.py` só lê para saber se o "
        "perfil da Steam do Snap cita o serviço; é o gancho da prova em lar de mentira, o produto "
        "instalado não o escreve e ligá-lo não abre feature nenhuma."
    ),
    "HEFESTO_RADIO_DIARIO_ROOT": (
        "23/09/2026, O-DIARIO-DO-RADIO-01 — desvia o diário dos motores ROOT "
        "(`diario_do_radio.caminho_do_diario_do_root`, a ponte privilegiada e o "
        "watchdog). Com a suíte no ar o leitor Python já não o abre sem este "
        "gancho, e a ponte o APAGA sob sudo junto com os outros ganchos: nenhum "
        "fluxo de quem usa passa por aqui, e o produto instalado não o escreve."
    ),
    "HEFESTO_USB_DIARIO": (
        "16/10/2026 — desvia o diário das portas USB de quem roda como usuário "
        "(`integrations/diario_do_usb.caminho_do_diario`), o irmão do HEFESTO_RADIO_DIARIO. "
        "É o gancho da régua e de quem mede à mão; o produto instalado não o escreve, e sem "
        "ele o diário mora em ~/.local/state. Ligá-lo não abre feature nenhuma."
    ),
    "HEFESTO_MEMORIA_ENSAIO": (
        "25/09/2026, ESQUECER-OS-CONTROLES-01 — a GUARDA do lar de mentira "
        "(`utils/memoria_dos_controles.conferir_o_ensaio`): ligada, qualquer "
        "raiz que resolva para o lar ou o `/var/lib` de verdade faz o comando "
        "RECUSAR antes de tocar em qualquer coisa, e o `Sistema` fica inerte "
        "(não para o daemon de verdade, não pergunta à Steam de verdade). É a régua quem a "
        "liga; o comando de quem usa nunca, e ligá-la não abre feature nenhuma."
    ),
    "HEFESTO_MEMORIA_BLUEZ": (
        "25/09/2026, ESQUECER-OS-CONTROLES-01 — desvia o armazenamento do BlueZ "
        "para o lar de mentira da régua (`Raizes.do_ambiente`). Sob root o "
        "desvio MORRE (`raizes_do_root` volta às raízes reais), e com as três "
        "raízes do root desviadas a parte do root roda no próprio processo, sem "
        "sudo. Nenhum fluxo de quem usa passa por aqui."
    ),
    "HEFESTO_MEMORIA_VARLIB": (
        "25/09/2026, ESQUECER-OS-CONTROLES-01 — desvia o `/var/lib/<slug>` (as "
        "cópias de pareamento e o diário do root) para o lar de mentira, com a "
        "mesma regra do `HEFESTO_MEMORIA_BLUEZ`: morre sob root, e desviar só "
        "parte das raízes do root faz o comando recusar."
    ),
    "HEFESTO_MEMORIA_GUARDADO_ROOT": (
        "25/09/2026, ESQUECER-OS-CONTROLES-01 — desvia a pasta onde a parte do "
        "root guarda (`/var/lib/hefesto-memoria-guardada`), com a mesma regra "
        "dos outros dois desvios do root. Nenhum fluxo de quem usa passa por aqui."
    ),
    "HEFESTO_MEMORIA_SISTEMA": (
        "25/09/2026, ESQUECER-OS-CONTROLES-01 — desvia a raiz onde o «limpa?» "
        "procura o que o install escreve no sistema (`/etc`, `/usr/local`, "
        "`/run`), para a régua montar um sistema de mentira. Sob root volta a "
        "`/`, e o «limpa?» só LÊ. Nenhum fluxo de quem usa passa por aqui."
    ),
    "HEFESTO_BROKER_GRACA_DA_ENTREGA_S": (
        "08/10/2026, DESLIGAR-O-HEFESTO-DEVOLVE-O-CONTROLE-AO-LINUX-01 — quanto "
        "o broker espera sem cliente antes de entregar o físico ao sistema "
        "(`_graca_da_entrega_do_ambiente` em "
        "`src/hefesto_dualsense4unix/broker/hidraw_broker.py:4425`). O "
        "padrão é a medida (30 s, o dobro do pior reinício do daemon), e "
        "nenhuma unit, install ou empacotamento a escreve: `0` é a válvula de "
        "quem depura o broker para voltar ao comportamento de antes. Nenhum "
        "fluxo de quem usa passa por aqui; se um dia o tempo for pedido na tela, vira "
        "promessa com porta."
    ),
    "HEFESTO_WIREPLUMBER_SISTEMA": (
        "13/10/2026, as regras do som no WirePlumber da distro — desvia as pastas de sistema "
        "que decidem a forma do drop-in (`wireplumber_forma` em "
        "`src/hefesto_dualsense4unix/utils/xdg_paths.py:143`; as "
        "irmãs em shell são `_wp_forma` em `scripts/doctor.sh:1027` e "
        "`_wp_forma` em `scripts/fix_wireplumber_default_source.sh:6`). O comentário do dono "
        "escreve a "
        "razão: existe para o teste e para o ensaio, e o lar de mentira declara um "
        "/usr/share/wireplumber falso. Nenhuma unit, install ou empacotamento a escreve, e "
        "ligá-la não abre feature nenhuma."
    ),
    "HEFESTO_RAIZ_DO_SYS": (
        "28/10/2026 — a raiz do `/sys` de onde o `maquina.json` lê a placa-mãe e os "
        "controladores USB (`utils/maquina.placa_daqui` e `familias_dos_controladores_usb`, "
        "pelo `RAIZ_DO_SYS_ENV`). O `tests/conftest.py` a desvia para um caminho que não "
        "existe, para a suíte não ler a placa da máquina de quem roda e não mandar o mapa local "
        "para o `maquina.json.de-outra-placa`; o "
        "`test_o_mapa_de_outra_placa_nao_vale_aqui` a aponta para um `/sys` de mentira "
        "com outra placa. É instrumento e não promessa: sem a chave o produto lê o `/sys` "
        "de verdade, nenhuma unit, install ou empacotamento a escreve, e ligá-la não abre "
        "feature nenhuma."
    ),
    "HEFESTO_AJUDANTE": (
        "29/11/2026 — o piloto de tela aponta o ajudante de root do atualizador "
        "para um dublê que recusa (O-PILOTO-DE-TELA-NAO-LE-A-MAQUINA-NEM-ALCANCA-O-SUDO-01); "
        "o `sudoers` só libera o caminho do install, então a chave nunca dá root a quem a "
        "vira. Viraria promessa se uma feature de quem usa a pedisse."
    ),
    "HEFESTO_RAIZ_DE_MENTIRA_LOG": (
        "29/11/2026 — o arquivo onde o `sudo` e o ajudante de mentira do piloto de tela "
        "anotam cada consulta recusada; só o piloto o escreve e o lê. Nenhuma feature se "
        "liga pela chave."
    ),
    "HEFESTO_RAIZ_PROC": (
        "30/11/2026 — a raiz dos processos que a pergunta do jogo aberto da Steam varre "
        "(`_raiz_dos_processos` em `integrations/steam_launch_options.py`; as irmãs em shell "
        "são o `disparo_do_udev.sh` e a `camada_de_maquina.sh`). O `tests/conftest.py` a "
        "desvia para uma pasta vazia e o teste do guarda para a do lar de mentira, para o jogo "
        "aberto na máquina de quem roda não decidir o teste. Nenhuma unit, install ou "
        "empacotamento a escreve, e ligá-la não abre feature nenhuma."
    ),
}

_PROMESSA_DE_AMBIENTE: dict[str, str] = {
    "HEFESTO_JOGADOR": (
        "02/10/2026 — o Hefesto PÕE esta chave no ambiente do script que quem usa escolhe para um "
        "gesto do controle (OS-GESTOS-DO-CONTROLE-FAZEM-O-QUE-DIZEM-01): o script lê de qual"
        " jogador e de qual transporte veio o gesto. Quem a liga é o próprio despachante, a cada "
        "gesto."
    ),
    "HEFESTO_TRANSPORTE": (
        "02/10/2026 — o Hefesto PÕE esta chave no ambiente do script que quem usa escolhe para um "
        "gesto do controle (OS-GESTOS-DO-CONTROLE-FAZEM-O-QUE-DIZEM-01): o script lê de qual"
        " jogador e de qual transporte veio o gesto. Quem a liga é o próprio despachante, a cada "
        "gesto."
    ),
    "HEFESTO_MOD_ID": (
        "13/10/2026, ADR-021 — o Hefesto PÕE esta chave no ambiente de cada modificação que "
        "abre (o id do manifesto): é o contrato do supervisor com a "
        "modificação filha, que a lê para "
        "falar com o serviço. Quem a liga é o próprio supervisor, a cada modificação aberta."
    ),
    "HEFESTO_MOD_SOCKET": (
        "13/10/2026, ADR-021 — o Hefesto PÕE esta chave no ambiente de cada modificação que "
        "abre (o caminho da porta do serviço): é o contrato do supervisor com a "
        "modificação filha, que a lê para "
        "falar com o serviço. Quem a liga é o próprio supervisor, a cada modificação aberta."
    ),
    "HEFESTO_MOD_FICHA": (
        "13/10/2026, ADR-021 — o Hefesto PÕE esta chave no ambiente de cada modificação que "
        "abre (a ficha que a porta confere): é o contrato do supervisor com a "
        "modificação filha, que a lê para "
        "falar com o serviço. Quem a liga é o próprio supervisor, a cada modificação aberta."
    ),
    "HEFESTO_MOD_DADOS": (
        "13/10/2026, ADR-021 — o Hefesto PÕE esta chave no ambiente de cada modificação que "
        "abre (a pasta de dados da modificação): é o contrato do supervisor com a "
        "modificação filha, que a lê para "
        "falar com o serviço. Quem a liga é o próprio supervisor, a cada modificação aberta."
    ),
    "HEFESTO_MOD_OPCOES": (
        "26/11/2026, O-QUE-E-DA-PESSOA-MORA-ONDE-A-CAIXA-SO-LE-01 — o Hefesto PÕE esta chave no "
        "ambiente de cada modificação que abre (o arquivo das opções da modificação, que dentro "
        "da caixa só se lê): é o contrato do supervisor com a modificação filha, que a lê para "
        "saber o que foi escolhido. Quem a liga é o próprio supervisor, a cada modificação aberta."
    ),
    "HEFESTO_MOD_API": (
        "13/10/2026, ADR-021 — o Hefesto PÕE esta chave no ambiente de cada modificação que "
        "abre (a versão da API das modificações): é o contrato do supervisor com a "
        "modificação filha, que a lê para "
        "falar com o serviço. Quem a liga é o próprio supervisor, a cada modificação aberta."
    ),
    "HEFESTO_DUALSENSE4UNIX_CONEXAO_ZUMBI": (
        "A chave que DESLIGA o vigia das conexões de rádio "
        "(daemon/subsystems/conexoes.py). É promessa de produto, de 18/09/2026: "
        "o produto evita sozinho problemas como este "
        "— o link que conecta e não vira controle deixa o DualSense no "
        "padrão de fábrica, barra azul e jogador 1. Por isso o vigia nasce "
        "LIGADA e a chave só serve para desligar: `is_enabled` devolve True "
        "quando a variável não existe, e o `_safe_start` do `run()` sobe o "
        "vigia. MEDIDO em 20/09/2026: ausente do ambiente = ligada, e o "
        "vigia leu a máquina de teste (três links em dois adaptadores, quatro "
        "controles com hidraw) acusando ZERO zumbis."
    ),
    "HEFESTO_BROKER_ALLOWED_UID": (
        "Um uid FIXO para o broker de hidraw atender "
        "(`ALLOWED_UID_ENV` em `src/hefesto_dualsense4unix/broker/hidraw_broker.py:98`). "
        "REMEDIDO em 13/10/2026 (O-BROKER-SERVE-QUEM-ESTA-NA-FRENTE-01, commit 7f1a5f562): "
        "a unit deixou de gravar uid, e o broker atende quem está na frente do seat, "
        "perguntado ao logind a cada pedido. A promessa de servir a sessão de quem usa continua; "
        "a mão de quem usa deixou de ser a env. Ver `_MAO_FORA_DO_AMBIENTE`."
    ),
    "HEFESTO_BROKER_LOGINCTL": (
        "13/10/2026, O-BROKER-SERVE-QUEM-ESTA-NA-FRENTE-01 — o caminho do `loginctl` que o "
        "broker pergunta (`LOGINCTL_ENV` em "
        "`src/hefesto_dualsense4unix/broker/hidraw_broker.py:99`, lida pelo `_loginctl`). É "
        "promessa de sistema, "
        "e não instrumento: o broker atende quem o logind diz que está na frente, e sem "
        "`loginctl` ele não atende ninguém. Nas distros do install os caminhos fixos "
        "`/usr/bin` e `/bin` bastam; o NixOS não tem nenhum dos dois, e quem LIGA a chave é o "
        "pacote Nix, que acrescenta o `Environment=` à unit com o `sed` do "
        "`packaging/nix/package.nix:286` (`HEFESTO_BROKER_LOGINCTL`). Os testes também a escrevem, "
        "para simular o logind "
        "ausente, mas não são eles que a sustentam."
    ),
    "HEFESTO_BROKER_NO_NASCE_FECHADO": (
        "Se o nó hidraw do DualSense físico NASCE FECHADO — `0600 root`, pela "
        "regra `assets/73-hefesto-ps5-controller.rules` da cura O-NO-NASCE-FECHADO-01, "
        "que o broker lê pelo `NO_NASCE_FECHADO_ENV` em "
        "`src/hefesto_dualsense4unix/broker/hidraw_broker.py:112`. É promessa de produto, de "
        "20/09/2026: o Hefesto tem prioridade em tudo, e isso vem no install "
        "por padrão. A chave acopla as duas metades da cura — "
        "a udev decide o NASCIMENTO do nó, e esta env conta ao broker qual é o "
        "REPOUSO para onde ele devolve o nó no restore/EOF. "
        "MEDIDO em 20/09/2026: LIGADA, por `Environment=` em "
        "`assets/systemd/hefesto-hidraw-broker.service:44` (`__NO_NASCE_FECHADO__`), com o valor "
        "renderizado pelo instalador (1 por default; 0 com `--no-fechar-o-no`)."
    ),
    "HEFESTO_DUALSENSE4UNIX_DUALSENSE_MIC_INTENDED": (
        "Declara que quem usa QUER o DualSense como microfone padrão do sistema "
        "(`HEFESTO_DUALSENSE4UNIX_DUALSENSE_MIC_INTENDED` em "
        "`src/hefesto_dualsense4unix/core/system_check.py:170`), e com isso cala o alarme do "
        "doctor. É "
        "escolha de quem usa por definição. REMEDIDO em 03/10/2026: a mão existe e não "
        "é a env — é a marca do gesto, que `install.sh --keep-dualsense-mic` "
        "grava (`fix_wireplumber_default_source` em `install.sh:3964`). Ver "
        "`_MAO_FORA_DO_AMBIENTE`."
    ),
    "HEFESTO_DUALSENSE4UNIX_KEYBOARD_EMULATION": (
        "Liga/desliga o teclado emulado (`HEFESTO_DUALSENSE4UNIX_KEYBOARD_EMULATION` em "
        "`src/hefesto_dualsense4unix/daemon/main.py:151`). É feature "
        "de quem usa e "
        "o próprio comentário de `src/hefesto_dualsense4unix/daemon/main.py:150-150` "
        "(`keyboard_emulation_enabled`) escreve a "
        "precedência: default < esta env "
        "< o `keyboard_emulation.flag`, que é a decisão de quem usa. MEDIDO em "
        "12/08/2026: LIGADA — não pela env, e sim pelo companheiro declarado em "
        "`_MAO_FORA_DO_AMBIENTE`."
    ),
    "HEFESTO_MOD_JOGOS": (
        "28/10/2026, A-PAREADO-MOSTRA-QUE-O-JOGO-APONTA-PARA-OUTRA-MAQUINA-01 — o Hefesto PÕE "
        "esta chave no ambiente da "
        "modificação que tem a permissão `jogos` (as pastas steamapps de toda biblioteca, só "
        "de leitura na caixa): é o contrato do supervisor com a modificação filha, que a lê "
        "para achar os jogos. Quem a liga é o próprio supervisor, a cada modificação aberta."
    ),
}

_MAO_FORA_DO_AMBIENTE: dict[str, tuple[str, str]] = {
    "HEFESTO_MOD_ID": (
        "mods/supervisor.py::Supervisor",
        "13/10/2026 — a mão é o supervisor das modificações: o `Supervisor._abrir` "
        "põe a chave no ambiente da modificação antes de abri-la "
        "(`HEFESTO_MOD_ID` em `src/hefesto_dualsense4unix/mods/supervisor.py:2318`), "
        "e o serviço o sobe pelo `Daemon._start_mods` (daemon/lifecycle.py). Não há "
        "`Environment=` a escrever: a chave nasce a cada modificação, para a filha, e não para "
        "o serviço.",
    ),
    "HEFESTO_MOD_SOCKET": (
        "mods/supervisor.py::Supervisor",
        "13/10/2026 — a mão é o supervisor das modificações: o `Supervisor._abrir` "
        "põe a chave no ambiente da modificação antes de abri-la "
        "(`HEFESTO_MOD_SOCKET` em `src/hefesto_dualsense4unix/mods/supervisor.py:2319`), "
        "e o serviço o sobe pelo `Daemon._start_mods` (daemon/lifecycle.py). Não há "
        "`Environment=` a escrever: a chave nasce a cada modificação, para a filha, e não para "
        "o serviço.",
    ),
    "HEFESTO_MOD_FICHA": (
        "mods/supervisor.py::Supervisor",
        "13/10/2026 — a mão é o supervisor das modificações: o `Supervisor._abrir` "
        "põe a chave no ambiente da modificação antes de abri-la "
        "(`HEFESTO_MOD_FICHA` em `src/hefesto_dualsense4unix/mods/supervisor.py:2320`), "
        "e o serviço o sobe pelo `Daemon._start_mods` (daemon/lifecycle.py). Não há "
        "`Environment=` a escrever: a chave nasce a cada modificação, para a filha, e não para "
        "o serviço.",
    ),
    "HEFESTO_MOD_DADOS": (
        "mods/supervisor.py::Supervisor",
        "13/10/2026 — a mão é o supervisor das modificações: o `Supervisor._abrir` "
        "põe a chave no ambiente da modificação antes de abri-la "
        "(`HEFESTO_MOD_DADOS` em `src/hefesto_dualsense4unix/mods/supervisor.py:2321`), "
        "e o serviço o sobe pelo `Daemon._start_mods` (daemon/lifecycle.py). Não há "
        "`Environment=` a escrever: a chave nasce a cada modificação, para a filha, e não para "
        "o serviço.",
    ),
    "HEFESTO_MOD_OPCOES": (
        "mods/supervisor.py::Supervisor",
        "26/11/2026 — a mão é o supervisor das modificações: o `Supervisor._abrir` "
        "põe a chave no ambiente da modificação antes de abri-la "
        "(`HEFESTO_MOD_OPCOES` em `src/hefesto_dualsense4unix/mods/supervisor.py:2322`), "
        "e o serviço o sobe pelo `Daemon._start_mods` (daemon/lifecycle.py). Não há "
        "`Environment=` a escrever: a chave nasce a cada modificação, para a filha, e não para "
        "o serviço.",
    ),
    "HEFESTO_MOD_API": (
        "mods/supervisor.py::Supervisor",
        "13/10/2026 — a mão é o supervisor das modificações: o `Supervisor._abrir` "
        "põe a chave no ambiente da modificação antes de abri-la "
        "(`HEFESTO_MOD_API` em `src/hefesto_dualsense4unix/mods/supervisor.py:2324`), "
        "e o serviço o sobe pelo `Daemon._start_mods` (daemon/lifecycle.py). Não há "
        "`Environment=` a escrever: a chave nasce a cada modificação, para a filha, e não para "
        "o serviço.",
    ),
    "HEFESTO_BROKER_ALLOWED_UID": (
        "broker/hidraw_broker.py::uid_da_sessao_ativa",
        "13/10/2026 — A MÃO É O DEFAULT (O-BROKER-SERVE-QUEM-ESTA-NA-FRENTE-01, commit "
        "7f1a5f562): sem a chave, o `main` do broker passa `uid_da_sessao_ativa` ao "
        "`BrokerState` como quem está na frente, e o logind responde a cada pedido. A env só "
        "FIXA um uid, e escrevê-la na unit seria voltar ao uid gravado que aquela cura tirou; "
        "os pacotes apagam a unit velha que ainda a traz (packaging/debian/postinst:30).",
    ),
    "HEFESTO_JOGADOR": (
        "daemon/subsystems/hotkey.py::start_hotkey_manager",
        "02/10/2026 — a mão é o despachante dos gestos: "
        "`src/hefesto_dualsense4unix/daemon/subsystems/hotkey.py:787` (`start_hotkey_manager`) "
        "cria o `_AtosDoGesto`, e o `_rodar_o_script_do_gesto` põe esta chave no ambiente do "
        "script de quem usa antes de rodá-lo (`_rodar_o_script_do_gesto` em "
        "`src/hefesto_dualsense4unix/daemon/subsystems/hotkey.py:2573`). Não há `Environment=` a "
        "escrever: a chave"
        " nasce a cada gesto, para o script, e não para o serviço.",
    ),
    "HEFESTO_TRANSPORTE": (
        "daemon/subsystems/hotkey.py::start_hotkey_manager",
        "02/10/2026 — a mão é o despachante dos gestos: "
        "`src/hefesto_dualsense4unix/daemon/subsystems/hotkey.py:787` (`start_hotkey_manager`) "
        "cria o `_AtosDoGesto`, e o `_rodar_o_script_do_gesto` põe esta chave no ambiente do "
        "script de quem usa antes de rodá-lo (`_rodar_o_script_do_gesto` em "
        "`src/hefesto_dualsense4unix/daemon/subsystems/hotkey.py:2573`). Não há `Environment=` a "
        "escrever: a chave"
        " nasce a cada gesto, para o script, e não para o serviço.",
    ),
    "HEFESTO_DUALSENSE4UNIX_CONEXAO_ZUMBI": (
        "daemon/subsystems/conexoes.py::ConexoesSubsystem",
        "A MÃO É O DEFAULT, e por isso não há porta que LIGUE esta chave: "
        "o vigia das conexões nasce de pé. `ConexoesSubsystem.is_enabled` "
        "devolve True quando a variável não existe no ambiente, e o "
        "`_safe_start` do `Daemon.run()` o sobe — a classe está no "
        "`SUBSYSTEM_REGISTRY` e tem chamador em produção. A env só serve "
        "para DESLIGAR, e uma chave que só desliga não pode exigir quem a "
        "ligue: procurar pela chave em `assets/` ou no `install.sh` seria "
        "medir a ausência de um `Environment=` que, se existisse, mataria a "
        "feature. Decisão de produto, 18/09/2026: o produto evita sozinho "
        "problemas como este — nada que nasça "
        "desligado cura o controle que conecta e não vira controle.",
    ),
    "HEFESTO_DUALSENSE4UNIX_KEYBOARD_EMULATION": (
        "utils/session.py::save_keyboard_emulation",
        "MEDIDO em 12/08/2026: a env é o degrau do MEIO de uma precedência de "
        "três, escrita em `src/hefesto_dualsense4unix/daemon/main.py:150-150` "
        "(`keyboard_emulation_enabled`) "
        "— default da dataclass "
        "(True) < "
        "esta env < `keyboard_emulation.flag`. Quem grava o flag é "
        "`save_keyboard_emulation`, e ele É chamado em produção "
        "(`save_keyboard_emulation` em `src/hefesto_dualsense4unix/daemon/lifecycle.py:1827`, "
        "dentro de "
        "`set_keyboard_emulation`, na "
        "borda que alterna o teclado em runtime — o endereço antigo, a linha 1300, caducou; "
        "RECONFERIDO em 26/08/2026, quando a frente da poda o mediu de novo "
        "JUSTAMENTE para saber se podia apagá-lo. Não pode: tem chamador vivo). "
        "Logo a FEATURE tem mão — a env é o atalho de quem quer forçar o degrau "
        "do meio sem gravar decisão nenhuma no disco de quem usa.",
    ),
    "HEFESTO_DUALSENSE4UNIX_DUALSENSE_MIC_INTENDED": (
        "core/system_check.py::system_warnings",
        "REMEDIDO em 03/10/2026, e a lacuna de 12/08 já estava curada desde "
        "26/08 (DROPIN-AMBIGUO-01): `install.sh --keep-dualsense-mic` grava a "
        "MARCA DO GESTO (`fix_wireplumber_default_source.sh --marcar-gesto-do-mic`, "
        "`fix_wireplumber_default_source` em `install.sh:3964`), e as duas perguntas leem o mesmo "
        "dono em cinco "
        "degraus — `system_warnings` pelo "
        "`_dualsense_mic_intended` em `src/hefesto_dualsense4unix/core/system_check.py:137` "
        "(chamada por `avisar_da_infra_no_boot` em "
        "`src/hefesto_dualsense4unix/core/system_check.py:351-360`, que o boot do daemon roda) "
        "e o doctor pelo "
        "`_prefere_mic_do_dualsense`. A env é o degrau 2 desses cinco, o atalho "
        "de quem exporta à mão; gravá-la no instalador daria uma SEGUNDA fonte "
        "de verdade para a mesma escolha, que é o defeito que o DROPIN-AMBIGUO "
        "curou.",
    ),
    "HEFESTO_MOD_JOGOS": (
        "mods/supervisor.py::Supervisor",
        "28/10/2026 — a mão é o supervisor das modificações: o `Supervisor._abrir` "
        "põe a chave no ambiente da modificação que tem a permissão `jogos` "
        "(`HEFESTO_MOD_JOGOS` em `src/hefesto_dualsense4unix/mods/supervisor.py:2330`), "
        "com as pastas de `pastas_dos_jogos`, e o serviço o sobe pelo `Daemon._start_mods` "
        "(daemon/lifecycle.py). Não há `Environment=` a escrever: a chave nasce a cada "
        "modificação, para a filha, e não para o serviço.",
    ),
}

_SEM_MAO_HOJE: dict[str, str] = {}


_RODADA_DO_PROTON = (
    "17/10/2026, O-DOCTOR-LE-O-RECIBO-DO-PROTON-FIXADO-01 — o doctor já lê o recibo "
    "(`qualificar_proton.linhas_do_doctor_desta_maquina`); esta função ESCREVE a linha nova do "
    "recibo, e quem a chama é a rodada do Proton candidato, "
    "`scripts/ensaios/a_rodada_do_proton_candidato.py` (só na VM ou no CI): é instrumento da "
    "qualificação, não do produto."
)

_NAO_E_PROMESSA: dict[str, str] = {
    "mods/kit/hefesto_mod.py::abrir_a_porta": (
        "29/11/2026, O-KIT-DE-QUEM-FAZ-EXTENSAO-01 — não é promessa ao produto: o docstring do "
        "kit diz «Copie este arquivo, sem mudá-lo, para a pasta da extensão: ``import hefesto_mod "
        "as kit``». Quem chama é a extensão, fora do pacote; o produto só o entrega (`mod novo`)."
    ),
    "mods/kit/hefesto_mod.py::Ambiente": (
        "29/11/2026, O-KIT-DE-QUEM-FAZ-EXTENSAO-01 — não é promessa ao produto: o docstring do "
        "kit diz «Copie este arquivo, sem mudá-lo, para a pasta da extensão: ``import hefesto_mod "
        "as kit``». Quem chama é a extensão, fora do pacote; o produto só o entrega (`mod novo`)."
    ),
    "mods/kit/hefesto_mod.py::ambiente_do_hefesto": (
        "29/11/2026, O-KIT-DE-QUEM-FAZ-EXTENSAO-01 — não é promessa ao produto: o docstring do "
        "kit diz «Copie este arquivo, sem mudá-lo, para a pasta da extensão: ``import hefesto_mod "
        "as kit``». Quem chama é a extensão, fora do pacote; o produto só o entrega (`mod novo`)."
    ),
    "mods/kit/hefesto_mod.py::esperar_o_fim": (
        "29/11/2026, O-KIT-DE-QUEM-FAZ-EXTENSAO-01 — não é promessa ao produto: o docstring do "
        "kit diz «Copie este arquivo, sem mudá-lo, para a pasta da extensão: ``import hefesto_mod "
        "as kit``». Quem chama é a extensão, fora do pacote; o produto só o entrega (`mod novo`)."
    ),
    "mods/kit/hefesto_mod.py::fim_pelo_sinal": (
        "29/11/2026, O-KIT-DE-QUEM-FAZ-EXTENSAO-01 — não é promessa ao produto: o docstring do "
        "kit diz «Copie este arquivo, sem mudá-lo, para a pasta da extensão: ``import hefesto_mod "
        "as kit``». Quem chama é a extensão, fora do pacote; o produto só o entrega (`mod novo`)."
    ),
    "mods/kit/hefesto_mod.py::Leitura": (
        "29/11/2026, O-KIT-DE-QUEM-FAZ-EXTENSAO-01 — não é promessa ao produto: o docstring do "
        "kit diz «Copie este arquivo, sem mudá-lo, para a pasta da extensão: ``import hefesto_mod "
        "as kit``». Quem chama é a extensão, fora do pacote; o produto só o entrega (`mod novo`)."
    ),
    "mods/kit/hefesto_mod.py::ler_as_opcoes": (
        "29/11/2026, O-KIT-DE-QUEM-FAZ-EXTENSAO-01 — não é promessa ao produto: o docstring do "
        "kit diz «Copie este arquivo, sem mudá-lo, para a pasta da extensão: ``import hefesto_mod "
        "as kit``». Quem chama é a extensão, fora do pacote; o produto só o entrega (`mod novo`)."
    ),
    "mods/kit/hefesto_mod.py::ler_com_teto": (
        "29/11/2026, O-KIT-DE-QUEM-FAZ-EXTENSAO-01 — não é promessa ao produto: o docstring do "
        "kit diz «Copie este arquivo, sem mudá-lo, para a pasta da extensão: ``import hefesto_mod "
        "as kit``». Quem chama é a extensão, fora do pacote; o produto só o entrega (`mod novo`)."
    ),
    "mods/kit/hefesto_mod.py::lista_do_qsettings": (
        "29/11/2026, O-KIT-DE-QUEM-FAZ-EXTENSAO-01 — não é promessa ao produto: o docstring do "
        "kit diz «Copie este arquivo, sem mudá-lo, para a pasta da extensão: ``import hefesto_mod "
        "as kit``». Quem chama é a extensão, fora do pacote; o produto só o entrega (`mod novo`)."
    ),
    "mods/kit/hefesto_mod.py::Porta": (
        "29/11/2026, O-KIT-DE-QUEM-FAZ-EXTENSAO-01 — não é promessa ao produto: o docstring do "
        "kit diz «Copie este arquivo, sem mudá-lo, para a pasta da extensão: ``import hefesto_mod "
        "as kit``». Quem chama é a extensão, fora do pacote; o produto só o entrega (`mod novo`)."
    ),
    "mods/kit/hefesto_mod.py::PortaDeMentira": (
        "29/11/2026, O-KIT-DE-QUEM-FAZ-EXTENSAO-01 — não é promessa ao produto: o docstring do "
        "kit diz «Copie este arquivo, sem mudá-lo, para a pasta da extensão: ``import hefesto_mod "
        "as kit``». Quem chama é a extensão, fora do pacote; o produto só o entrega (`mod novo`)."
    ),
    "mods/kit/hefesto_mod.py::RecusaDaPorta": (
        "29/11/2026, O-KIT-DE-QUEM-FAZ-EXTENSAO-01 — não é promessa ao produto: o docstring do "
        "kit diz «Copie este arquivo, sem mudá-lo, para a pasta da extensão: ``import hefesto_mod "
        "as kit``». Quem chama é a extensão, fora do pacote; o produto só o entrega (`mod novo`)."
    ),
    "mods/kit/hefesto_mod.py::SemPortaError": (
        "29/11/2026, O-KIT-DE-QUEM-FAZ-EXTENSAO-01 — não é promessa ao produto: o docstring do "
        "kit diz «Copie este arquivo, sem mudá-lo, para a pasta da extensão: ``import hefesto_mod "
        "as kit``». Quem chama é a extensão, fora do pacote; o produto só o entrega (`mod novo`)."
    ),
    "mods/kit/hefesto_mod.py::xdg": (
        "29/11/2026, O-KIT-DE-QUEM-FAZ-EXTENSAO-01 — não é promessa ao produto: o docstring do "
        "kit diz «Copie este arquivo, sem mudá-lo, para a pasta da extensão: ``import hefesto_mod "
        "as kit``». Quem chama é a extensão, fora do pacote; o produto só o entrega (`mod novo`)."
    ),
    "daemon/subsystems/quem_mexe.py::teve_entrada": (
        "26/10/2026, A-HAPTICA-E-DO-JOGO-SEM-PORTAO-DE-QUEM-MEXE-01 — instrumento de ensaio: o "
        "portão de quem mexe saiu do produto, e a pergunta «o físico teve entrada» ficou só para "
        "`scripts/ensaios/a_entrada_que_nasce_sozinha.py` e para a régua da entrada sozinha."
    ),
    "integrations/telemetria_de_corrida.py::montar_o_pacote": (
        "22/10/2026, A-TELEMETRIA-DA-CORRIDA-CHEGA-AO-GATILHO-01 — instrumento de teste: o "
        "docstring diz «o inverso de ``ler_o_pacote``, para os testes e o ensaio sem jogo». O "
        "produto lê o pacote que o jogo manda (`ler_o_pacote`); nunca monta um."
    ),
    "integrations/temperatura_da_maquina.py::calor_da_maquina": (
        "22/10/2026, A-LUZ-DE-AMBIENTE-E-DE-AVISO-01 — a leitura avulsa, sem guardar nada (o "
        "docstring: «o calor de agora, sem guardar nada»), que os testes usam para comparar "
        "máquinas. O produto lê pelo `LeitorDoCalor` (daemon/subsystems/luz_animada.py), que "
        "guarda a leitura dois segundos e redescobre o sensor que some."
    ),
    "interface/folha_da_casa.py::com_o_piso": (
        "20/10/2026, OS-ALVOS-E-A-LETRA-CRESCEM-E-A-INTERFACE-GANHA-TAMANHO-01 — é do gerador do "
        "desenho, não do produto: os geradores da 02 e da 09 (`interface/aba02.py`, `aba09.py`, "
        "a chamada `com_o_piso`) põem o piso de alvo e de letra na cabeça da página; o produto "
        "lê a página já gerada e a folha do usuário (`FOLHA_DA_CASA`), nunca esta função."
    ),
    "interface/caixa_da_janela.py::letra_da_casa": (
        "29/11/2026, O-MAPA-DAS-PORTAS-NASCE-DA-PAGINA-DE-HOJE-01 — é do gerador do desenho, não "
        "do produto: o gerador da calibração (`interface/calibrar.py`, a chamada "
        "`caixa_da_janela.letra_da_casa` em `documento`) e o do mapa das entradas "
        "(`interface/pagina_do_mapa.py`, que enche o marcador `__LETRA_DA_CASA__` do molde "
        "`mockup/moldes/mapa-das-portas.html`) escrevem com a função a letra da casa na cabeça da "
        "página; o produto lê a página já gerada. Entrou aqui quando o produto deixou de importar "
        "o gerador do mapa (o `arranjo_desta_maquina` lê as constantes de `dados_do_mapa`)."
    ),
    "integrations/pad_usb.py::quem_ficou_no_uhid": (
        "16/10/2026 — FERRAMENTA DE DIAGNÓSTICO. Quem chama é o `scripts/doctor.sh`, num "
        "heredoc Python, para dizer que pad ficou no uhid desde o último `daemon_starting`; "
        "o daemon não precisa da conta, porque é ele quem decide o canal."
    ),
    "integrations/qualificar_proton.py::linha_do_recibo": _RODADA_DO_PROTON,
    "core/protocolo_dsu.py::validar_saida": (
        "13/10/2026, O-SERVIDOR-DSU-LEVA-O-TOQUE-E-O-MOVIMENTO-AO-EMULADOR-01 — é o oráculo "
        "dos testes, não do produto: o docstring do módulo diz que a função é «o inverso de cada "
        "montar_*», para recusar o pacote que o Azahar recusaria, e o único leitor é "
        "`tests/unit/test_o_protocolo_dsu_fala_o_que_o_emulador_aceita.py:134` (`validar_saida`). "
        "O ensaio "
        "`scripts/ensaios/o_dsu_chega_ao_emulador.py` não a usa, de propósito: ele não "
        "importa nada do produto. O servidor só monta pacotes; quem os lê é o emulador."
    ),
    "interface/pacotes/a08_conexoes.py::html_da_grade_de_tipos": (
        "15/10/2026, O-APARELHO-DO-BLUETOOTH-SEM-TIPO-SE-NOMEIA-PELA-PESSOA-01 — é do gerador "
        "do desenho, não do produto: o `interface/aba08.py` (a chamada `_pacote08."
        "html_da_grade_de_tipos`) escreve pela função a janela «O que é este aparelho?» no mockup, "
        "e o produto a mostra pela página publicada; o gesto que grava a escolha é "
        "`a08_conexoes.aparelho_tipo`, e a lista das nove respostas é a mesma "
        "(`TIPOS_DA_GRADE`)."
    ),
    "interface/desenho_da_experimental.py::janela_pintada": (
        "28/11/2026 — instrumento de teste: o docstring diz «o miolo que a ponte deixa na "
        "janela da extensão»; no produto quem pinta é o script da ponte, e a função refaz em "
        "Python o mesmo corte para as réguas (`test_a_chave_da_extensao_liga_e_desliga.py`, "
        "`test_a_chave_da_extensao_obedece_ao_que_a_tela_mostra.py`, "
        "`test_o_tema_aceita_o_css_de_quem_usa.py`). Entrou aqui quando a CSP fez o `monta` "
        "importar o módulo, que deixou de se alcançar pelo próprio texto."
    ),
    "interface/desenho_dos_lancadores.py::Quadro": (
        "28/11/2026 — instrumento de teste: o pacote da aba no produto sai de "
        "`pacotes/a07_lancadores.py`, que não usa a classe; a classe junta os cartões e a contagem "
        "para as réguas da 07 (`test_a_aba_07_lancadores_fecha_as_linhas.py`, "
        "`test_a_aba_lancadores_diz_a_verdade.py`, `test_o_cartao_da_steam_nao_narra.py`). Entrou "
        "aqui quando a CSP fez o `monta` importar o módulo, que deixou de se alcançar pelo "
        "próprio `__all__`."
    ),
    "interface/mapa.py::glifo_do_controle": (
        "28/11/2026 — é do gerador do desenho: o docstring diz «mora com a silhueta, fora do "
        "produto: só os geradores o leem» (`interface/aba03.py` e `aba05.py`)."
        "Entrou aqui quando a CSP fez o `monta` importar o módulo (28/11/2026)."
    ),
    "interface/monta.py::modo_auto": (
        "16/10/2026 — é do gerador do desenho, não do produto, como o `par_de_modos`: os "
        "geradores da 02 à 05 (`interface/aba02.py` a `aba05.py`, a chamada "
        "`monta_.modo_auto`) escrevem com a função o botão único do «Modo automático»; o "
        "produto o acende pelo `aria-pressed` da base comum."
    ),
    "interface/monta.py::vaga_da_extensao": (
        "01/11/2026 — é do gerador do desenho, não do produto, como o `modo_auto` ao lado: os "
        "geradores da 02 à 05 e da 10 (`interface/aba02.py` a `aba05.py` e `aba10.py`, a chamada "
        "`vaga_da_extensao`) escrevem com a função a vaga vazia ao lado do Modo automático; o "
        "produto a enche pelo `pacote` da aba (`monta.campo_da_extensao`, chamado de "
        "`a02_controles` a `a05_vibracao` e de `a10_perfis`)."
    ),
    "interface/monta.py::par_de_modos": (
        "08/10/2026, O-MODO-AUTOMATICO — é do gerador do desenho, não do produto: os geradores "
        "da 03 e da 04 (`interface/aba03.py` e `aba04.py`, a chamada `monta_.par_de_modos`) "
        "escrevem com a função os dois botões do modo no mockup; o produto acende o botão pelo "
        "`pacote` da aba (`a03_gatilhos.modo_dos_gatilhos_do_perfil`, "
        "`a04_iluminacao.modo_da_luz_do_perfil`)."
    ),
    "interface/pacotes/fios.py::vivos": (
        "11/11/2026 — é instrumento da suíte, não promessa ao produto: o docstring "
        "diz «A suíte pergunta isto ao fim de cada teste», e quem pergunta é "
        "`tests/unit/test_o_fio_da_interface_morre_com_o_teste.py`; o produto só "
        "solta o fio (`soltar`), não precisa contá-lo."
    ),
    "interface/pacotes/a11_calibrar_sensores.py::bloco_de_nascenca": (
        "07/10/2026, A-MIRA — é do gerador do desenho, não do produto: os geradores "
        "da 06, da 08 e da 10 (`interface/aba06.py`, `aba08.py`, `aba10.py`, o import "
        "`_mira_de_nascenca`) escrevem com a função a cena da Mira no mockup; o produto pinta "
        "os quatro números pelo `pacote` da aba, do `mira` que o daemon devolve."
    ),
    "core/acoes_do_gesto.py::por_grupo": (
        "02/10/2026 — é do gerador do desenho, não do produto: `interface/aba06.py` "
        "(o gerador do mockup da Navegação) monta com a função as opções da tabela dos seis "
        "gestos; o pacote da aba lê o vocabulário pelo `tabela` e pelo `GESTOS`."
    ),
    "integrations/endpoint_de_haptica.py::nome_do_endpoint": (
        "02/10/2026 — é o instrumento, não promessa ao produto: `scripts/o_basico.py` "
        "(o retrato do básico) o importa para casar cada controle com o nome do "
        "endpoint da háptica; o produto monta o nome pelo dono da marca do aparelho."
    ),
    "core/formas_do_endereco.py::formas_do_endereco": (
        "28/09/2026, O-REGISTRO-COPIADO-NAO-ENTREGA-O-ENDERECO-01 — são as "
        "formas de UM endereço para as RÉGUAS, e não uma promessa ao produto: "
        "a docstring diz «É o que as réguas de forma procuram», e o item 9 da "
        "sprint nomeia quem as lê (`scripts/check_o_endereco_em_toda_forma.py`, "
        "`scripts/check_endereco_de_radio.py` e "
        "`tests/unit/test_docs_mac_anonimato.py`), que `scripts/` e `tests/` "
        "não contam para este portão. O produto mascara por `mascarar` e "
        "`mascarar_endereco`, que não precisam das formas."
    ),
    "core/faixa_sintetica.py::e_endereco_sintetico": (
        "18/09/2026, UM-NUMERO-SO-01 — é a leitura da lista de faixas de teste "
        "desta casa, e o dono da lista existe para o PORTÃO, não para o produto. "
        "As três faixas moravam digitadas dentro de "
        "`scripts/check_faixa_sintetica.py`, que não é pacote; quando o "
        "produto precisou da mesma lista, a alternativa era digitá-la de novo "
        "do outro lado — duas definições de \"é lixo\", que é como esta casa "
        "fabrica divergência. Quem a chama é `check_faixa_sintetica.py` (o "
        "`--limpar`, que o `doctor --fix` roda), e `scripts/` não conta para "
        "este portão. **E a ausência de chamador em produção é MEDIDA, não "
        "descuido:** a primeira cura de 18/09 expurgava a faixa dentro do "
        "`identity.order_entries` e foi RECUADA pela suíte no mesmo dia — 27 "
        "réguas desta casa usam `aa:bb:cc` como endereço de controle de "
        "verdade, e 236 arquivos a citam. Expurgar no produto é regra sobre a "
        "nossa suíte, não sobre o aparelho."
    ),
    "integrations/censo_dos_lancadores.py::sabe_ler": (
        "09/09/2026, LANCADORES-ZERO-01 — é a pergunta que uma RÉGUA faz ao "
        "módulo, e não uma promessa ao produto: a tela nunca a chama, porque "
        "`biblioteca_do_cartao` já devolve o estado certo para os quatro "
        "casos (`LIDO`, `NUNCA_ABERTO`, `ILEGIVEL`, `SEM_BIBLIOTECA`) e a "
        "frase sai de `BibliotecaDoLancador.resumo`. Perguntar "
        "\"sei ler?\" antes de ler seria a segunda verdade sobre a mesma "
        "tabela `_LEITORES`. Quem chama é "
        "`tests/unit/test_a_aba_lancadores_diz_a_verdade.py::"
        "test_os_cinco_lancadores_ganharam_leitor_de_biblioteca`, que existe "
        "para reprovar no dia em que um dos cinco perder o leitor — a régua "
        "que ANTES provava o contrário, e que escrevia o próprio gatilho de "
        "virada. Evidência: `tests/unit/"
        "test_o_censo_dos_lancadores_le_a_biblioteca.py`, 13 casos com lar de "
        "mentira; arrancar o leitor do Heroic reprova oito."
    ),
    "interface/frases_banidas.py::texto_visivel_no_produto": (
        "06/09/2026, A-REGUA-DA-PALAVRA-VE-O-PRODUTO-01 — é a irmã de "
        "`texto_visivel` e não é promessa pela MESMA razão: o produto não lê a "
        "própria página, ele a ESCREVE. A diferença entre as duas é o que a "
        "folha do piloto esconde (`.nota{display:none !important}`), e a função "
        "existe porque a régua acusava 34 ocorrências de `mesa` \"em o "
        "produto\" sobre uma tela que não mostrava nenhuma. Quem chama são o "
        "portão `tests/unit/test_a_palavra_mesa_nao_chega_a_tela.py` "
        "(`test_a_palavra_nao_e_lida_em_nenhuma_das_dez_paginas_do_produto`) e "
        "o instrumento `interface/olhar.py --palavra --publicado` — os dois "
        "mundos que este portão não conta, e com razão. Evidência: "
        "`tests/unit/test_a_regua_da_palavra_ve_o_produto.py`, que a morde nos "
        "dois sentidos — arrancar a folha devolve as 34, e apagar a tela "
        "inteira reprova em `test_a_leitura_do_produto_nao_apaga_a_tela`."
    ),
    "interface/frases_banidas.py::texto_visivel": (
        "06/09/2026, A-PALAVRA-MESA-SAI-01 — é a LEITURA de uma régua, e o "
        "produto nunca lê a própria página: ele a ESCREVE. Quem chama são o "
        "portão `tests/unit/test_a_palavra_mesa_nao_chega_a_tela.py` e o "
        "instrumento `interface/olhar.py --palavra`, que são os dois mundos "
        "que esta régua não conta, e com razão. A função vive no módulo da lista "
        "porque a decisão que aplica é a MESMA — o que está dentro de "
        "`<code>` é nome interno e não é palavra de tela —, e duas cópias "
        "dessa decisão divergiriam no dia em que a lista ganhasse a segunda "
        "palavra. Evidência: o docstring da função cita a conferência contra o "
        "`innerText` do Chrome, e o `test_o_stripper_nao_engole_a_dica_nem_"
        "inventa_tamanho` a morde."
    ),
    "interface/frases_banidas.py::roteiros_de": (
        "24/10/2026, A-LEITURA-DOS-ROTEIROS-E-DE-REGUA-E-NAO-PROMESSA-01 — é a "
        "terceira leitura da régua pelo `html.parser` (OS-ALERTAS-DO-CODEQL-"
        "ZERAM-01, `e86a522e8`), irmã de `texto_visivel`, e não é promessa "
        "pela mesma razão: o produto não lê a própria página, ele a ESCREVE. "
        "Quem chama é o gerador `interface/aba10.py` (instrumento, podado da "
        "conta) e os testes. Evidência: o docstring de `tests/unit/"
        "test_o_html_das_reguas_e_lido_pelo_parser.py`, e os casos "
        "`test_os_roteiros_vem_com_os_atributos` e `test_o_roteiro_nao_inclui_"
        "o_que_esta_em_comentario`, que a mordem."
    ),
    "interface/monta.py::larg_rotulos": (
        "Auxiliar do gerador do mockup (`larg_rotulos` em "
        "`src/hefesto_dualsense4unix/interface/monta.py:360`), "
        "chamado só pelos "
        "dez `interface/abaNN.py` — que são INSTRUMENTO e saem da conta pela poda de "
        "`promessas_sem_caminho`. O produto não gera página em tempo de execução: "
        "ele lê o HTML já escrito em `interface/paginas/`. MEDIDO em 01/09/2026."
    ),
    "interface/pacotes/a01_jogar.py::mascaras_montaveis": (
        "Pergunta ao catálogo do vpad quais máscaras o produto SABE MONTAR "
        "(`external_mask.mascaras_validas`), e quem a chama é o GERADOR da aba "
        "Jogar — `src/hefesto_dualsense4unix/interface/aba01.py:292` (`montaveis`) e "
        "`src/hefesto_dualsense4unix/interface/aba01.py:30` (`mascaras_montaveis`) —, "
        "que é INSTRUMENTO e sai da "
        "conta pela poda de `promessas_sem_caminho`. "
        "E ISSO ESTÁ CERTO, e a razão é do dado: a lista de máscaras montáveis "
        "é do CÓDIGO, e não do estado da máquina: não muda entre dois tiques. "
        "Por isso o chip cinza do `Nintendo Pro` vai CRAVADO no HTML publicado, "
        "em vez de ser repintado dez vezes por segundo com a mesma resposta. "
        "A IRMÃ da função é do produto e não está aqui: `mascara_do_controle` (o "
        "gesto) recusa em tempo de execução lendo a mesma fonte, e é a irmã que "
        "põe a frase no cartão quando alguém clica assim mesmo. "
        "MEDIDO em 04/09/2026, na leva das quinze queixas de uso."
    ),
    "interface/monta.py::monta": (
        "O gerador do esqueleto das dez páginas. A página que ele escreve É o que o "
        "WebView renderiza, mas quem o chama são os dez `interface/abaNN.py`, que "
        "são INSTRUMENTO: rodam à mão, escrevem em `mockup/`, e o produto lê o HTML já "
        "pronto de `interface/paginas/`. A poda dos instrumentos em "
        "`promessas_sem_caminho` tira os geradores da conta e, com eles, os "
        "chamadores desta função. MEDIDO em 01/09/2026."
    ),
    "interface/monta.py::botao_cinza": (
        "Auxiliar do gerador do mockup (a peça S-03 da D-03, 04/09/2026), que "
        "quem chama são os dez `interface/abaNN.py` — INSTRUMENTO, e por isso fora da "
        "conta pela poda de `promessas_sem_caminho`. É a mesma classificação que "
        "`interface/monta.py::monta` carrega logo acima, pela mesma razão medida: "
        "o produto não gera página em tempo de execução, ele lê o HTML já escrito "
        "em `interface/paginas/`. O docstring da função diz o mecanismo, e a "
        "régua `tests/unit/test_o_botao_cinza_diz_a_razao.py` a exercita."
    ),
    "core/virtual_motion.py::sensores_vivos_na_janela": (
        "SENSOR-DE-VERDADE-01, 04/09/2026. Régua do ENSAIO no aparelho, não "
        "promessa ao produto: a função lê uma janela "
        "de motion e diz que sensor ainda carrega dado. Quem a chama é "
        "`scripts/ensaios/o_jogo_para_de_ver_o_giro.py` — instrumento, e por "
        "isso fora da conta. O produto não precisa da função: quem decide o que sai "
        "é `janela_com_sensores`, fiada no `_emit` do `PhysicalReportReader`. O "
        "docstring da função diz o limite (zero num quadro é indício, não prova) e "
        "`tests/unit/test_o_sensor_desliga_de_verdade.py` a exercita."
    ),
    "daemon/subsystems/identity.py::reset_identity_registry": (
        "MEDIDO em 12/08/2026. Instrumento de isolamento entre casos: o próprio "
        "docstring diz `APENAS testes — isola estado entre casos`, e o corpo "
        "descarta o singleton `_registry`. Chamá-lo em produção apagaria a "
        "numeração dos controles no meio da sessão de quem usa."
    ),
    "integrations/desktop_notifications.py::reset_once_cache": (
        "MEDIDO em 12/08/2026. Instrumento: docstring `útil em testes`, corpo "
        "esvazia `_announced_once`. Irmã da anterior, para a dedução por "
        "`once_key` não vazar de um caso para o seguinte."
    ),
    "utils/logging_config.py::reset_for_tests": (
        "MEDIDO em 12/08/2026. Instrumento, e o nome o declara. Reconfigura o "
        "logging entre casos; em produção o logging é configurado uma vez, no "
        "início do processo, e reconfigurá-lo perderia handlers."
    ),
    "mods/instalador.py::gravar_registro": (
        "29/11/2026, O-REGISTRO-DAS-EXTENSOES-TEM-TRAVA-E-COPIA-01. Instrumento de teste e de "
        "ensaio de tela, e o docstring o diz: «grava o que recebe, e uma leitura velha apagaria "
        "o que outro gravou no meio». O produto muda o registro só por `mudar_o_registro`, sob "
        "o `flock`; os testes e os ensaios montam um registro inteiro e o gravam por aqui."
    ),
    "utils/nome_do_fio.py::desinstalar": (
        "26/11/2026, OS-FIOS-DO-SERVICO-TEM-NOME-E-CUSTO-MEDIDO-01. Instrumento de teste, e o "
        "docstring o diz: «Devolve o nascimento original dos fios; para os testes». Em produção "
        "o `instalar` roda uma vez na subida do serviço e o nome vale até o processo sair."
    ),
    "utils/nome_do_fio.py::nome_no_kernel": (
        "26/11/2026, OS-FIOS-DO-SERVICO-TEM-NOME-E-CUSTO-MEDIDO-01. Instrumento de teste: lê de "
        "volta o `comm` de UM fio, e é por essa leitura que "
        "`tests/unit/test_os_fios_do_servico_tem_nome.py` prova que o nome chegou ao kernel. O "
        "produto lê o `comm` de todos os fios de uma vez, pelo `custo_dos_fios` que o `doctor` "
        "chama."
    ),
    "integrations/uhid_gamepad.py::capture_dualsense_blueprint": (
        "MEDIDO em 12/08/2026. Ferramenta de diagnóstico, e o docstring o diz em "
        "maiúsculas: `(DIAGNÓSTICO)`, `irmã de scripts/capture_blueprint.py`. "
        "Está FORA do caminho de criação do vpad desde a VPAD-03/BT-01 de "
        "propósito, e o docstring explica por quê: por Bluetooth cada "
        "GET_REPORT num controle ocioso estoura o timeout de 5 s do hidp com "
        "EIO. Religá-la seria a regressão, não a cura."
    ),
    "core/system_check.py::vagas_do_pad_em_usb": (
        "12/10/2026, a TAREFA-2 do par do pad (235e398c7) — FERRAMENTA DE "
        "DIAGNÓSTICO. Quem chama é o `check_o_pad_em_usb` de `scripts/doctor.sh`, "
        "num heredoc Python, para avisar quando o `usbip_vudc` carregou com menos "
        "vagas que o teto: o `modprobe num=8` do broker não troca o `num` de um "
        "módulo já carregado, e a docstring da função diz o mesmo. O produto não "
        "precisa perguntar: o broker já cai na primeira porta livre e o pad que "
        "sobra nasce uhid."
    ),
    "broker/hidraw_broker.py::physical_nodes_exposure": (
        "13/09/2026, RESTOS-DA-ONDA-DOIS-01 — FERRAMENTA DE DIAGNÓSTICO desde "
        "hoje. O chamador em produção era "
        "`EmulationActionsMixin._steam_input_excecao_status`, que a aba 07 "
        "chamava a cada leitura do cartão da Steam só para medir o `efetiva`, "
        "e o `efetiva` já não chegava à tela desde a FRASES-E-DICAS-03. A "
        "sprint tirou a varredura, e a nota datada está na docstring de "
        "`EmulationActionsMixin._steam_input_excecoes`. Quem continua "
        "chamando é o `_censo_de_fisicos` de `scripts/doctor.sh`, num heredoc "
        "Python, e o comentário dele diz por quê: é o MESMO critério de físico "
        "que o broker usa, e duas réguas para a mesma pergunta já produziram "
        "alarme falso nesta casa. Desde a RESTOS-DA-ONDA-TRES-01 a docstring da "
        "função diz o mesmo: só o `doctor.sh` consulta. Evidência: "
        "`tests/unit/test_r06_status_honesto.py::TestExposicaoDoFisico` a "
        "exercita, e `tests/unit/test_os_restos_da_onda_dois.py::"
        "test_a_07_a_leitura_do_steam_input_nao_varre_hidraw` reprova se a 07 "
        "voltar a chamá-la."
    ),
    "integrations/kernel_cmdline.py::plan_cmdline": (
        "RECLASSIFICADA em 26/08/2026, e esta entrada SUBSTITUI uma que morava "
        "em `_SEM_CAMINHO_HOJE` afirmando um FATO ERRADO: que *'enquanto o "
        "shell do install for o dono, este módulo é uma segunda implementação "
        "da mesma regra em outra linguagem'*. Não existe segunda implementação. "
        "O instalador IMPORTA este próprio módulo, num heredoc Python do passo "
        "`3e` (`sys.path.insert(0, root/'src')`, depois `kc.plan_tokens(tokens)` "
        "e `kc.forbidden_reintroductions(actions)`), e o `install.sh` declara a "
        "política com todas as letras: *'quem DECIDE é o módulo puro "
        "integrations/kernel_cmdline.py (100% stdlib, testável); aqui só "
        "traduzimos o plano'*. A regra tem UM dono, e é este arquivo. "
        "O que sobra é diferença de FORMA, não de regra, e é por isso que a "
        "função não é promessa sem caminho: a produção nunca tem o "
        "`/proc/cmdline` cru na mão — lê tokens do JSON do kernelstub ou da "
        "linha do GRUB — e por isso chama a irmã `plan_tokens`, que É alcançada. "
        "Esta é a porta de string crua, irmã do `apply_plan` logo abaixo e da "
        "mesma espécie: quem tem a linha inteira usa. NÃO foi podada de "
        "propósito; a nota datada está no docstring da função."
    ),
    "integrations/kernel_cmdline.py::apply_plan": (
        "MEDIDO em 12/08/2026. Instrumento: o docstring diz `SIMULA o plano "
        "sobre os tokens (para testes e para o doctor comparar)` e `Não toca "
        "sistema nenhum`. Quem de fato escreve a linha de comando do kernel é "
        "o instalador, em shell; esta função existe para prever o resultado."
    ),
    "profiles/curva_propria.py::gerar_tabela_markdown": (
        "MEDIDO em 22/08/2026, e isto SUBSTITUI a nota de 15/08 que o dava por "
        "fiado em produção. O docstring "
        "(`gerar_tabela_markdown` em "
        "`src/hefesto_dualsense4unix/profiles/curva_propria.py:234-235`) "
        "diz o que ele é: gera a tabela de "
        "`docs/protocol/curvas-proprias.md`. O único chamador é "
        "`scripts/gerar-tabela-de-curvas.py:52-83` (`gerar_tabela_markdown`), que roda no CI com "
        "`--check` "
        "(`.github/workflows/ci.yml:526` (`curvas`)). Gerador de documentação é instrumento, "
        "e instrumento não é caminho de produção — a mesma linha que vale para "
        "`tests/`."
    ),

    "utils/memoria_dos_controles.py::conferir_a_casa": (
        "25/09/2026, ESQUECER-OS-CONTROLES-01 — é o «a máquina está limpa?» da "
        "rotina de controle de qualidade, e quem o chama é "
        "`scripts/guardar-e-devolver-a-casa.py limpa`. Não tem chamador no "
        "produto POR CONSTRUÇÃO, e o docstring do script diz por quê: ele roda "
        "DEPOIS do `uninstall.sh`, quando o comando do Hefesto e a `.venv` já "
        "não existem, com o `python3` do sistema carregando este módulo pelo "
        "caminho. Um ponto de entrada do produto que o chamasse não existiria "
        "na hora em que a pergunta é feita."
    ),
    "interface/pacotes/a08_conexoes.py::rotulo_do_controle": (
        "26/09/2026, A-08-O-CHECKUP-ABSORVE-A-GESTAO-01 — o rótulo LONGO do "
        "controle («Sony • Player N • plástico • via») deixou de ser pintado "
        "pelo tique quando a linha da Gestão virou o cartão, que mostra o "
        "`rotulo_curto_do_controle`. Quem o chama é o gerador da 08 "
        "(`interface/aba08.py`, o `rotulo = _pacote08.rotulo_do_controle` e a "
        "régua interna que confere que o lugar vazio não o traz) — é o dono do "
        "texto que o desenho escreve, e o gerador não é caminho do produto."
    ),
    "core/o_modo_no_ar.py::modo_contra_o_ar": (
        "28/09/2026, O-DOCTOR-PERGUNTA-O-MODO-E-A-HORA-DO-PAD-01 — FERRAMENTA "
        "DE DIAGNÓSTICO. Quem a chama é o `check_o_modo_no_ar` de "
        "`scripts/doctor.sh`, num heredoc Python, com o `daemon.state_full` do "
        "socket; e o doctor roda no fim de todo install (a conferência final "
        "do `install.sh`). A docstring do módulo diz o mesmo: «Quem lê é o "
        "`doctor.sh`». A tela não a lê de propósito (a sprint, item 3: um aviso "
        "novo na tela é desenho). Evidência: "
        "`tests/unit/test_o_doctor_pergunta_o_modo_e_a_hora_do_pad.py::"
        "TestODoctorPergunta` roda a checagem pelo doctor."
    ),
    "core/o_modo_no_ar.py::ModoDoJogador": (
        "28/09/2026, O-DOCTOR-PERGUNTA-O-MODO-E-A-HORA-DO-PAD-01 — a linha que "
        "`modo_contra_o_ar` devolve e que o `check_o_modo_no_ar` de "
        "`scripts/doctor.sh` imprime pela `frase()`. Mesma razão da função: "
        "ferramenta de diagnóstico, sem caminho na tela por decisão da sprint."
    ),
    "core/o_modo_no_ar.py::hora_do_pad": (
        "28/09/2026, O-DOCTOR-PERGUNTA-O-MODO-E-A-HORA-DO-PAD-01 — FERRAMENTA "
        "DE DIAGNÓSTICO. Quem a chama é o `check_a_hora_do_pad` de "
        "`scripts/doctor.sh`, num heredoc Python, com o diário do kernel e o "
        "da unit do daemon; o produto não lê diário. A docstring do módulo "
        "diz: «Quem lê é o `doctor.sh`». Evidência: "
        "`tests/unit/test_o_doctor_pergunta_o_modo_e_a_hora_do_pad.py::"
        "TestAHoraDoPad` e o `test_a_noite_reprova_a_hora_no_doctor`."
    ),
    "core/o_modo_no_ar.py::HoraDoPad": (
        "28/09/2026, O-DOCTOR-PERGUNTA-O-MODO-E-A-HORA-DO-PAD-01 — a medida que "
        "`hora_do_pad` devolve e que o `check_a_hora_do_pad` de "
        "`scripts/doctor.sh` imprime pela `frase()`. Mesma razão da função: "
        "ferramenta de diagnóstico, e o produto não lê diário."
    ),
    "interface/monta.py::folha_das_cores": (
        "29/09/2026, A-TELA-PERGUNTA-AO-DONO-01 — a folha inteira dos 28 modelos "
        "é INSTRUMENTO, não promessa ao produto: quem a chama são os geradores das "
        "abas 05 e 06 (`aba05.FOLHA_DOS_28`, `aba06`) e a mesa de medição "
        "(`scripts/mesa_de_medicao.py`), e nem `interface/abaNN.py` nem "
        "`scripts/` contam para este portão. A página publicada leva a folha "
        "podada de cada desenho (`monta._so_o_colorway`)."
    ),
    "interface/monta.py::folha_de_realce": (
        "29/09/2026, A-TELA-PERGUNTA-AO-DONO-01 — a regra CSS do `apertados=` de "
        "`monta.svg` é do INSTRUMENTO: quem a chama é a mesa de medição "
        "(`scripts/mesa_de_medicao.py`), e nenhuma aba aponta uma peça do "
        "desenho. A primeira aba que precisar apontar uma peça publica esta folha "
        "e passa `apertados=`; até lá, `scripts/` não conta para este portão."
    ),
    "integrations/alto_falante_bt.py::common_de_audio": (
        "29/09/2026, O-ALTO-FALANTE-TEM-UM-CAMINHO-SO-01 — INSTRUMENTO, não "
        "promessa, e a nota de 28/09/2026 no docstring o diz: o `0x35` da ponte "
        "não leva `common` (`ARRANJO_035`). Quem chama são os ensaios do rádio "
        "(`scripts/ensaios/o_som_que_sai.py` e os irmãos) e as réguas da bomba e "
        "do governador, que o importam deste módulo com nome e assinatura fixos."
    ),
    "integrations/alto_falante_bt.py::fonte_com_ritmo": (
        "29/09/2026, O-ALTO-FALANTE-TEM-UM-CAMINHO-SO-01 — INSTRUMENTO, não "
        "promessa, e a nota de 28/09/2026 no docstring o diz: a ponte lê o "
        "monitor do nó por `pw-record`, que já entrega no tempo real "
        "(`fonte_do_monitor_do_no`). Quem chama é o ensaio no aparelho "
        "(`scripts/ensaios/o_som_que_sai.py`) e as réguas da bomba e do "
        "governador."
    ),
    "integrations/alto_falante_bt.py::diagnosticar": (
        "29/09/2026, O-ALTO-FALANTE-TEM-UM-CAMINHO-SO-01 — DIAGNÓSTICO DE "
        "ENSAIO, e a nota de 28/09/2026 no docstring o diz: quem chama é o "
        "ensaio `scripts/ensaios/o_som_que_sai.py --sink`. O produto pergunta o "
        "que precisa a `a_ponte_do_radio_pode_subir` e a "
        "`ha_gravador_de_monitor`; o laudo fica no módulo porque a frase da "
        "libopus dele tem régua própria."
    ),
    "integrations/arranjo_da_mesa.py::adaptadores_da_mesa": (
        "29/09/2026, A-CONEXOES-DIZ-O-QUE-O-PRODUTO-JA-MEDE-01 — não é promessa "
        "ao produto: `adaptadores_da_mesa` é parte da gêmea Python do motor do "
        "arranjo que nasceu em JavaScript no mapa das entradas e vive no molde "
        "`mockup/moldes/mapa-das-portas.html`, presa a ele pelos "
        "testes de equivalência "
        "(`tests/unit/test_arranjo_da_mesa_bate_com_o_mockup.py`). A escolha "
        "entre esta régua e a do `plano_de_radio` cabe ao produto, com a "
        "divergência medida na mão "
        "(D-A-REGUA-DO-ARRANJO-SE-DECIDE-COM-A-DIVERGENCIA-NA-MAO, "
        "`tests/unit/test_as_duas_reguas_do_arranjo_divergem_onde.py`): apagá-la "
        "decidiria a escolha, e ligá-la também."
    ),
    "integrations/arranjo_da_mesa.py::candidatas": (
        "29/09/2026, A-CONEXOES-DIZ-O-QUE-O-PRODUTO-JA-MEDE-01 — não é promessa "
        "ao produto: `candidatas` é parte da gêmea Python do motor do arranjo que "
        "nasceu em JavaScript no mapa das entradas e vive no molde "
        "`mockup/moldes/mapa-das-portas.html`, presa a ele pelos "
        "testes de equivalência "
        "(`tests/unit/test_arranjo_da_mesa_bate_com_o_mockup.py`). A escolha "
        "entre esta régua e a do `plano_de_radio` cabe ao produto, com a "
        "divergência medida na mão "
        "(D-A-REGUA-DO-ARRANJO-SE-DECIDE-COM-A-DIVERGENCIA-NA-MAO, "
        "`tests/unit/test_as_duas_reguas_do_arranjo_divergem_onde.py`): apagá-la "
        "decidiria a escolha, e ligá-la também."
    ),
    "integrations/arranjo_da_mesa.py::consequencias": (
        "29/09/2026, A-CONEXOES-DIZ-O-QUE-O-PRODUTO-JA-MEDE-01 — não é promessa "
        "ao produto: `consequencias` é parte da gêmea Python do motor do arranjo "
        "que nasceu em JavaScript no mapa das entradas e vive no molde "
        "`mockup/moldes/mapa-das-portas.html`, presa a ele pelos "
        "testes de equivalência "
        "(`tests/unit/test_arranjo_da_mesa_bate_com_o_mockup.py`). A escolha "
        "entre esta régua e a do `plano_de_radio` cabe ao produto, com a "
        "divergência medida na mão "
        "(D-A-REGUA-DO-ARRANJO-SE-DECIDE-COM-A-DIVERGENCIA-NA-MAO, "
        "`tests/unit/test_as_duas_reguas_do_arranjo_divergem_onde.py`): apagá-la "
        "decidiria a escolha, e ligá-la também."
    ),
    "integrations/arranjo_da_mesa.py::plano_dos_controles": (
        "29/09/2026, A-CONEXOES-DIZ-O-QUE-O-PRODUTO-JA-MEDE-01 — não é promessa "
        "ao produto: `plano_dos_controles` é parte da gêmea Python do motor do "
        "arranjo que nasceu em JavaScript no mapa das entradas e vive no molde "
        "`mockup/moldes/mapa-das-portas.html`, presa a ele pelos "
        "testes de equivalência "
        "(`tests/unit/test_arranjo_da_mesa_bate_com_o_mockup.py`). A escolha "
        "entre esta régua e a do `plano_de_radio` cabe ao produto, com a "
        "divergência medida na mão "
        "(D-A-REGUA-DO-ARRANJO-SE-DECIDE-COM-A-DIVERGENCIA-NA-MAO, "
        "`tests/unit/test_as_duas_reguas_do_arranjo_divergem_onde.py`): apagá-la "
        "decidiria a escolha, e ligá-la também."
    ),
    "integrations/arranjo_da_mesa.py::qualidade": (
        "29/09/2026, A-CONEXOES-DIZ-O-QUE-O-PRODUTO-JA-MEDE-01 — não é promessa "
        "ao produto: `qualidade` é parte da gêmea Python do motor do arranjo que "
        "nasceu em JavaScript no mapa das entradas e vive no molde "
        "`mockup/moldes/mapa-das-portas.html`, presa a ele pelos "
        "testes de equivalência "
        "(`tests/unit/test_arranjo_da_mesa_bate_com_o_mockup.py`). A escolha "
        "entre esta régua e a do `plano_de_radio` cabe ao produto, com a "
        "divergência medida na mão "
        "(D-A-REGUA-DO-ARRANJO-SE-DECIDE-COM-A-DIVERGENCIA-NA-MAO, "
        "`tests/unit/test_as_duas_reguas_do_arranjo_divergem_onde.py`): apagá-la "
        "decidiria a escolha, e ligá-la também."
    ),
    "integrations/arranjo_da_mesa.py::reexame": (
        "29/09/2026, A-CONEXOES-DIZ-O-QUE-O-PRODUTO-JA-MEDE-01 — não é promessa "
        "ao produto: `reexame` é parte da gêmea Python do motor do arranjo que "
        "nasceu em JavaScript no mapa das entradas e vive no molde "
        "`mockup/moldes/mapa-das-portas.html`, presa a ele pelos "
        "testes de equivalência "
        "(`tests/unit/test_arranjo_da_mesa_bate_com_o_mockup.py`). A escolha "
        "entre esta régua e a do `plano_de_radio` cabe ao produto, com a "
        "divergência medida na mão "
        "(D-A-REGUA-DO-ARRANJO-SE-DECIDE-COM-A-DIVERGENCIA-NA-MAO, "
        "`tests/unit/test_as_duas_reguas_do_arranjo_divergem_onde.py`): apagá-la "
        "decidiria a escolha, e ligá-la também."
    ),
    "integrations/arranjo_da_mesa.py::sem_entrada": (
        "29/09/2026, A-CONEXOES-DIZ-O-QUE-O-PRODUTO-JA-MEDE-01 — não é promessa "
        "ao produto: `sem_entrada` é parte da gêmea Python do motor do arranjo "
        "que nasceu em JavaScript no mapa das entradas e vive no molde "
        "`mockup/moldes/mapa-das-portas.html`, presa a ele pelos "
        "testes de equivalência "
        "(`tests/unit/test_arranjo_da_mesa_bate_com_o_mockup.py`). A escolha "
        "entre esta régua e a do `plano_de_radio` cabe ao produto, com a "
        "divergência medida na mão "
        "(D-A-REGUA-DO-ARRANJO-SE-DECIDE-COM-A-DIVERGENCIA-NA-MAO, "
        "`tests/unit/test_as_duas_reguas_do_arranjo_divergem_onde.py`): apagá-la "
        "decidiria a escolha, e ligá-la também."
    ),
    "integrations/arranjo_da_mesa.py::variante_por_id": (
        "29/09/2026, A-CONEXOES-DIZ-O-QUE-O-PRODUTO-JA-MEDE-01 — não é promessa "
        "ao produto: `variante_por_id` é parte da gêmea Python do motor do "
        "arranjo que nasceu em JavaScript no mapa das entradas e vive no molde "
        "`mockup/moldes/mapa-das-portas.html`, presa a ele pelos "
        "testes de equivalência "
        "(`tests/unit/test_arranjo_da_mesa_bate_com_o_mockup.py`). A escolha "
        "entre esta régua e a do `plano_de_radio` cabe ao produto, com a "
        "divergência medida na mão "
        "(D-A-REGUA-DO-ARRANJO-SE-DECIDE-COM-A-DIVERGENCIA-NA-MAO, "
        "`tests/unit/test_as_duas_reguas_do_arranjo_divergem_onde.py`): apagá-la "
        "decidiria a escolha, e ligá-la também."
    ),
    "app/actions/mode_transition.py::apply_mode": (
        "03/10/2026, O-CODIGO-SEM-CHAMADOR-LIGA-OU-SAI-01 — é o instrumento do "
        "piloto da aba Controles, não promessa ao produto: só "
        "`src/hefesto_dualsense4unix/interface/controles_vivos.py:699` (`apply_mode`) a chama "
        "(instrumento, fora do "
        "fecho do "
        "`hefesto_vivo`). A janela viva monta a MESMA sequência pelo dono "
        "único "
        "(`plan_mode_transition` em `src/hefesto_dualsense4unix/app/actions/jogar/painel.py:266`), "
        "e a "
        "executa pela ponte (`interface/pacotes/a01_jogar.py`, `PROVAS`). Sai "
        "com o piloto da aba Controles."
    ),
    "app/mic_monitor.py::MicMonitor": (
        "03/10/2026, O-CODIGO-SEM-CHAMADOR-LIGA-OU-SAI-01 — é o instrumento do "
        "piloto da aba Controles, não promessa ao produto: só "
        "`src/hefesto_dualsense4unix/interface/controles_vivos.py:782` (`MicMonitor`) o instancia "
        "(instrumento). A "
        "janela "
        "viva desenha a onda do microfone por `integrations/ondas_de_som` "
        "(`ligar` em `src/hefesto_dualsense4unix/interface/hefesto_vivo.py:4328`) e o daemon "
        "publica o estado "
        "do "
        "mudo; as funções soltas do módulo (`sinks_dualsense`, `muted_de_saida`) "
        "seguem chamadas por `app/audio_saida.py`. Sai com o piloto."
    ),
    "integrations/cor_do_plastico.py::ler_pelo_cabo": (
        "03/10/2026, O-CODIGO-SEM-CHAMADOR-LIGA-OU-SAI-01 — é o instrumento da "
        "ensaio, não promessa ao produto: `scripts/mesa_de_medicao.py:730` (`ler_pelo_cabo`) e "
        "`scripts/ensaios/a_folha_dos_ensaios.py:390` (`ler_pelo_cabo`) leem a cor do plástico "
        "pelo cabo com a função. O produto lê pela porta do broker "
        "(`tests/unit/test_a_cor_do_plastico_entra_pela_porta_do_broker.py`), "
        "sem passar por esta função."
    ),
    "integrations/plano_de_radio.py::microfone_nasce_ligado": (
        "03/10/2026, O-CODIGO-SEM-CHAMADOR-LIGA-OU-SAI-01 — é o DONO declarado do "
        "padrão «o microfone nasce ligado», não promessa ao produto: "
        "`src/hefesto_dualsense4unix/profiles/schema.py:2802` (`microfone_nasce_ligado`) e "
        "`src/hefesto_dualsense4unix/profiles/schema.py:3177` (`microfone_nasce_ligado`) o citam "
        "em `dono=` por nome, e "
        "`tests/unit/test_nasce_ligado_01_nenhuma_feature_nasce_muda.py` "
        "(`test_o_dono_declarado_resolve`) importa o endereço e reprova se ele "
        "sumir. A frase que o lia na tela saiu com a janela GTK."
    ),
    "integrations/varredura_do_radio.py::Varredura": (
        "03/10/2026, O-CODIGO-SEM-CHAMADOR-LIGA-OU-SAI-01 — é o instrumento da "
        "ensaio e o dono de dois números, não promessa ao produto: "
        "`scripts/ensaios/o_travamento_fator_a_fator.py:884` (`quem_esta_varrendo`) pergunta quem "
        "varre "
        "com a classe, e `QUEDA_MINIMA_MEDIDA` e `QUEDA_MAXIMA_MEDIDA` são os que o "
        "`scripts/doctor.sh:3073` (`Discovering`) cita (régua: "
        "`tests/unit/test_a_varredura_do_radio_se_le_e_custa.py`). A janela "
        "viva lê quem varre do dono do BlueZ, no próprio processo "
        "(src/hefesto_dualsense4unix/interface/pacotes/a08_conexoes.py:3183 (`varrendo`))."
    ),
    "integrations/varredura_do_radio.py::quem_esta_varrendo": (
        "03/10/2026, O-CODIGO-SEM-CHAMADOR-LIGA-OU-SAI-01 — é o instrumento da "
        "ensaio, não promessa ao produto: a pergunta ao `Discovering` do BlueZ "
        "é feita por `scripts/ensaios/o_travamento_fator_a_fator.py:884` (`quem_esta_varrendo`) e "
        "medida por `tests/unit/test_o_bluez_tem_um_dono.py`. Irmã de "
        "`::Varredura`, que carrega a razão."
    ),
    "integrations/varredura_do_radio.py::varredura_recente": (
        "03/10/2026, O-CODIGO-SEM-CHAMADOR-LIGA-OU-SAI-01 — é a memória curta da "
        "pergunta, não promessa ao produto: o laço do GTK que a chamava "
        "(`_aplicar_estado`) saiu com a janela GTK, e hoje só a régua "
        "`tests/unit/test_a_varredura_do_radio_se_le_e_custa.py:477` (`varredura_recente`) a "
        "exercita. "
        "Irmã de `::Varredura`, que carrega a razão."
    ),
    "integrations/censo_do_barramento.py::hub_em_comum": (
        "03/10/2026, O-CODIGO-SEM-CHAMADOR-LIGA-OU-SAI-01 — lápide de feature "
        "ADIADA, não promessa ao produto: a linha «um hub acima de todos os "
        "adaptadores» saiu da tela com a seção «Rádio e Adaptadores» em "
        "23/09/2026 (TRANSPLANTE-DA-SECAO-01), por decisão de quem coordenou, "
        "e `docs/data/paridade-gtk-html.csv` (linha «O hub em comum acima de "
        "todos os adaptadores») registra que a volta é decisão de produto. A função "
        "e as provas ficam em `tests/unit/test_o_censo_le_o_barramento_inteiro.py`."
    ),
    "integrations/censo_do_gabinete.py::contagens_declaradas": (
        "03/10/2026, O-CODIGO-SEM-CHAMADOR-LIGA-OU-SAI-01 — lápide de feature "
        "ADIADA, não promessa ao produto: as duas contagens do gabinete, lado a "
        "lado, saíram da tela em 23/09/2026 (TRANSPLANTE-DA-SECAO-01) porque o "
        "desenho aprovado não tem onde caibam, e "
        "`docs/data/paridade-gtk-html.csv` (linha «As contagens do gabinete») "
        "deixa a volta como decisão de produto. O dono fica com a função, sem chamador."
    ),
    "integrations/censo_do_gabinete.py::pergunta_pendente": (
        "03/10/2026, O-CODIGO-SEM-CHAMADOR-LIGA-OU-SAI-01 — irmã de "
        "`::contagens_declaradas`, que carrega a razão: a pergunta que só quem usa "
        "responde («quantas entradas USB o gabinete tem?») saiu da tela em "
        "23/09/2026 junto com as contagens, e a volta cabe ao produto decidir "
        "(`docs/data/paridade-gtk-html.csv`, linha «As contagens do gabinete»)."
    ),
    "integrations/window_detect.py::backend_ve_nome_do_processo": (
        "03/10/2026, O-CODIGO-SEM-CHAMADOR-LIGA-OU-SAI-01 — lápide de feature "
        "ADIADA, não promessa ao produto: o aviso de que o `process_name` não "
        "casa nesta máquina (PROCESSO-CEGO-01) morava na página avançada do "
        "editor de perfis, que a interface nova ainda não tem — adiada por "
        "prazo em 06/09/2026, e `D-0609-ADIAMENTO-NAO-E-REMOCAO` manda a linha "
        "ficar na régua da paridade. A tabela de backends e as provas "
        "(`tests/unit/test_o_nome_do_processo_que_nao_casa.py`) ficam."
    ),
    "profiles/curva_propria.py::CurvaPropria": (
        "03/10/2026, decisão pelo padrão da casa (o mais reversível na dúvida): "
        "FICA. É a entrega da regra R3 do clean-room — o dado e a origem nunca se "
        "separam —, e `docs/protocol/curvas-proprias.md:16-22` (`medido_por`) e `NOTICE:217-223` "
        "dizem que o arquivo fica; a decisão de 29/08/2026 "
        "(`D-A-CORRENTE-DO-CLEAN-ROOM-SAI`) tirou a corrente CR-03, CR-04 e "
        "CR-06, não o formato da CR-02. Nenhum módulo de `src/` o importa e não "
        "existe curva própria no repositório."
    ),
    "profiles/curva_propria.py::CatalogoCurvasProprias": (
        "03/10/2026, FICA, pela mesma decisão de `::CurvaPropria`: é o catálogo "
        "compartilhado do formato da CR-02, e o único leitor dele é "
        "`scripts/gerar-tabela-de-curvas.py:53` (`CatalogoCurvasProprias`), o gerador de "
        "`docs/protocol/curvas-proprias.md`, que o `NOTICE:217-223` cita. "
        "Apagá-lo quebra o gerador e a entrega da R3."
    ),
    "interface/pacotes/a03_gatilhos.py::sem_comentarios_de_css": (
        "15/10/2026, D-1510-ACIONAMENTO-E-IMERSAO-EM-BIBLIOTECAS-SEPARADAS — é do gerador do "
        "desenho, não do produto: o `interface/aba03.py` (o gerador do mockup dos Gatilhos, "
        "o import de `src/hefesto_dualsense4unix/interface/aba03.py:37` (`sem_comentarios_de_css`) "
        "e a chamada de "
        "`src/hefesto_dualsense4unix/interface/aba03.py:696` (`sem_comentarios_de_css`)) tira com "
        "a função os `/* … */` do CSS para "
        "conferir "
        "a grade `minmax(0,1fr)` antes de gravar o desenho; o produto só renderiza a página "
        "publicada. O commit 6b5e2e917 tirou o outro chamador, a régua da página antiga."
    ),
    "app/telas/vibracao.py::degraus_da_forca": (
        "21/10/2026 — é do gerador do desenho, não do produto: o `interface/aba05.py` (o import "
        "de `src/hefesto_dualsense4unix/interface/aba05.py:50` (`degraus_da_forca`) e a "
        "conferência de "
        "`src/hefesto_dualsense4unix/interface/aba05.py:84` (`degraus_da_forca`)) confere "
        "com a função "
        "que os degraus do "
        "desenho são os do "
        "produto antes de gravar o mockup. O 80d0008c5 tirou o chamador do produto com o gesto "
        "`forca`, e a entrada do `a05_vibracao.py::degrau_da_faixa`, que saiu da árvore, sai junto."
    ),
    "interface/pacotes/a08_conexoes.py::html_da_descoberta": (
        "02/12/2026, A-CONEXOES-LIMPA-O-MAPA-UNICO-E-O-RADIO-LEVA-OS-QUATRO-COM-TUDO-01 — é do "
        "gerador do desenho, não do produto: o `interface/aba08.py` (a lista `TELAS`) escreve pela "
        "função a janela «Descobrir a faixa» no mockup, e o produto a mostra pela página "
        "publicada; o passo da vez chega pelos campos de `a08_conexoes.campos_da_descoberta`, e "
        "quem fecha a janela é o gesto `a08_conexoes.receptor_cancelar`."
    ),
    "interface/pacotes/a08_conexoes.py::botao_do_usar_como": (
        "02/12/2026, A-CONEXOES-LIMPA-O-MAPA-UNICO-E-O-RADIO-LEVA-OS-QUATRO-COM-TUDO-01 — é do "
        "gerador do desenho, não do produto: o `interface/aba08.py` escreve pela função o botão "
        "«Pedal e botões USB» da fileira da Gestão no mockup, e o produto o mostra pela página "
        "publicada; quem o apaga sem aparelho de entrada é o campo `acionador-nenhum` de "
        "`a08_conexoes.campos_do_acionador`, e quem arma a janela é o gesto "
        "`a08_conexoes.usar_como_botoes`."
    ),
    "interface/pacotes/a08_conexoes.py::html_do_acionador": (
        "20/10/2026 — é do gerador do desenho, não do produto, como o `html_da_grade_de_tipos`: "
        "o `interface/aba08.py` (a chamada `_pacote08.html_do_acionador`) escreve com a função a "
        "janela do acionador no mockup, e o produto a mostra pela página publicada."
    ),
    "interface/pacotes/a08_conexoes.py::html_do_teste": (
        "29/11/2026 — é do gerador do desenho, como o `html_do_acionador`: o `interface/aba08.py` "
        "(a chamada `_pacote08.html_do_teste`) escreve com a função a janela «Testar o controle» "
        "no mockup, e o produto a mostra pela página publicada; o miolo vivo é o "
        "`campos_do_teste`."
    ),
    "interface/pacotes/a08_conexoes.py::html_do_diagnostico": (
        "01/12/2026 — é do gerador do desenho, como o `html_do_teste`: o `interface/aba08.py` "
        "(a chamada `_pacote08.html_do_diagnostico`) escreve com a função a janela «Diagnóstico» "
        "no mockup, e o produto a mostra pela página publicada; o miolo vivo é o "
        "`campos_do_diagnostico`."
    ),
    "app/actions/jogar/painel.py::modo_lembrado": (
        "30/10/2026 — é o instrumento do piloto da aba Controles e da régua do opt-out, não "
        "promessa ao produto: o único leitor no produto era o aviso do opt-out antigo da Jogar, "
        "que saiu por decisão de produto em b99bac069 "
        "(O-AVISO-DO-OPT-OUT-ANTIGO-SAI-COM-OS-NOMES-VELHOS-01). "
        "Hoje só `src/hefesto_dualsense4unix/interface/controles_vivos.py:655` (`modo_lembrado`) a "
        "chama (instrumento, fora do fecho do `hefesto_vivo`), e a "
        "`tests/unit/test_o_desligado_de_ontem_01.py:47` (`modo_lembrado`) prova pela função que o "
        "opt-out continua gravado. Sai com o piloto da aba Controles."
    ),
    "integrations/storm_doctor.py::classificar_o_historico": (
        "30/10/2026 — FERRAMENTA DE DIAGNÓSTICO. Quem chama é o `scripts/doctor.sh:3288` "
        "(`classificar_o_historico`), num heredoc Python, para resumir as famílias do rádio no "
        "kernel-watch (régua: `tests/unit/test_o_doctor_resume_as_familias_do_radio.py`). O "
        "leitor do produto era o sino da Conexões, que saiu com tudo o que só ele usava em "
        "114ffb079 (D-2910-A-CONEXOES-SEM-ONDE-FICA-SINO-E-TITULO-DOS-OUTROS)."
    ),
    "integrations/storm_doctor.py::laudo_dos_resets_do_diario": (
        "21/11/2026 — FERRAMENTA DE DIAGNÓSTICO. Quem chama é o `scripts/doctor.sh:3367` "
        "(`laudo_dos_resets_do_diario`), num heredoc Python, para contar por porta os resets do "
        "cabo lidos do diário do USB (régua: "
        "`tests/unit/test_o_reset_do_cabo_se_registra_por_porta.py`). Nenhuma tela lê a contagem."
    ),
    "integrations/audio_control.py::esperar_os_avisos": (
        "23/11/2026 — instrumento de teste: o docstring diz «Todo fio de aviso terminou dentro de "
        "``teto_s``?», e quem pergunta é a fixture que separa um caso do outro "
        "(`tests/conftest.py:2335` (`esperar_os_avisos`)) e a régua do volume do microfone. O "
        "produto não espera esses fios: cada um nasce com `daemon=True`, morre com o serviço e "
        "se aposenta sozinho quando a geração do aviso muda."
    ),
    "integrations/audio_control.py::esquecer_os_volumes_dos_controles": (
        "23/11/2026 — instrumento de teste: o docstring diz «a régua começa limpa», e o único "
        "chamador fora da régua é a fixture de `tests/conftest.py:2334` "
        "(`esquecer_os_volumes_dos_controles`). No produto o volume guardado por controle tem de "
        "atravessar a queda e a volta do canal; esquecê-lo é exatamente o defeito que a cura de "
        "37b02e221 fechou."
    ),
}

_SEM_CAMINHO_HOJE: dict[str, str] = {
    # sai com: A-BATERIA-DA-PORTA-VEM-DE-TODO-CONTROLE-01
    "daemon/subsystems/bateria_da_mesa.py::BateriaDaMesa": (
        "04/12/2026 — a carga de cada controle no `battery.change` "
        "(A-BATERIA-DA-PORTA-VEM-DE-TODO-CONTROLE-01). O caminho se perde no laço do serviço "
        "(`Daemon._poll_loop`, em `daemon/lifecycle.py`), que ainda publica a carga do primário: o "
        "arquivo está em voo no motor acessível e a troca espera a costura dele. Fecha quando o "
        "laço chamar `BateriaDaMesa.publicar` nos dois ramos."
    ),
    # sai com: A-PONTE-DA-COMUNIDADE-CHEGA-AO-JOGO-QUE-ABRE-SEM-PERFIL-01
    "profiles/loader.py::aplicar_a_ponte_da_comunidade": (
        "30/11/2026 — a ponte da comunidade só entra em jogo sem perfil ou com o de fábrica "
        "(OS-PERFIS-DE-JOGO-SE-COMPARTILHAM-PELA-COMUNIDADE-01). "
        "O caminho se perde antes do loader: nada busca o perfil da comunidade quando o jogo "
        "abre, e a tela que o importaria espera desenho escolhido. Fecha quando o jogo que abre "
        "sem perfil pedir a ponte e chamar esta função."
    ),
    # sai com: O-DEGRAU-DO-MEIO-E-A-FRASE-DA-FAIXA-SE-LIGAM-DEPOIS-DA-B9-02
    "integrations/radio_da_mesa.py::ordem_de_ceder": (
        "09/10/2026 — o degrau do meio antes do corte inteiro "
        "(A-PONTE-SE-OTIMIZA-ATE-QUATRO-NO-ULTRA-NUM-ADAPTADOR-01). "
        "O caminho se perde no governador do rádio, que ainda corta a ponte inteira: o "
        "`DEGRAU_DO_MEIO_LIGADO` nasceu `False` "
        "em `src/hefesto_dualsense4unix/integrations/radio_da_mesa.py:651` "
        "(`DEGRAU_DO_MEIO_LIGADO`) até a "
        "máquina de teste de quatro com ponte. Fecha quando a medida ligar o degrau e o "
        "governador chamar esta ordem."
    ),
    # sai com: O-CARREGADOR-DE-MOD-SO-COM-A-CHAVE-MEMORIA-02
    "integrations/receitas_de_ambiente.py::override_do_carregador": (
        "02/11/2026 — o override do carregador de mod (o UE4SS) só com a chave «Memória» ligada "
        "(A-PORTA-LE-O-ESTADO-QUE-A-RECEITA-DECLARA-01). O caminho se perde no ambiente que o "
        "daemon entrega ao wrapper "
        "(`src/hefesto_dualsense4unix/integrations/receitas_de_ambiente.py:393` "
        "(`ambiente_do_jogo`)), que não o pede, porque o pedido do carregador não chega a ele. "
        "A chave já chega ao lançamento (A-PORTA-LE-O-ESTADO-QUE-A-RECEITA-DECLARA-02); fecha "
        "quando o pedido do carregador chegar ao ambiente com a chave."
    ),


    # fica: a decisão D-COSTURA-BLUEZ (25/08) deixa o script dono do alias,
    "integrations/apelido_do_dongle.py::costurar_a_mesa": (
        "MEDIDO em 22/08/2026, RECONFERIDO em 23/08 e DECIDIDO em 25/08: é "
        "promessa ao produto e o caminho está DELIBERADAMENTE fechado — o "
        "docstring de hoje (`reparo` em "
        "`src/hefesto_dualsense4unix/integrations/apelido_do_dongle.py:374`) "
        "diz só o que a função faz, e a razão mora na "
        "`D-COSTURA-BLUEZ`, abaixo. Desde `a75a514` (22/08, "
        "21h26) o `scripts/bt_active_mode.sh:186` (`COM_NINTENDO`) itera TODOS os adaptadores "
        "que hospedam Nintendo (`_hci_com_nintendo` em `scripts/bt_active_mode.sh:149`), e o mesmo "
        "commit "
        "registra que resolveu 'a duplicidade … dois escritores do mesmo "
        "alias'. "
        "ONDE O CAMINHO SE PERDE, e é de propósito: ligar esta função no "
        "install ou no arranque do daemon RECRIA a duplicidade que aquele "
        "commit desfez — dois escritores do mesmo alias de BlueZ. "
        "O QUE A FECHA: nada, e é isso que mudou. A pergunta de dono virou "
        "`D-COSTURA-BLUEZ` em `docs/data/decisoes-de-produto.csv` e foi DECIDIDA em "
        "25/08/2026 — **o script continua dono**. Esta entrada deixou de ser "
        "uma pergunta em aberto e passou a ser o registro de uma escolha: dar "
        "chamador a esta função é REGRESSÃO até que a decisão seja revertida, "
        "e quando for, o `bt_active_mode.sh` para de costurar NO MESMO commit."
    ),
}


_DECORADORES_DE_FRAMEWORK = frozenset(
    {"command", "callback", "hookimpl", "gesto", "registrar"})


@dataclass(frozen=True)
class Promessa:
    """Um símbolo público de módulo — o sítio onde o produto promete algo."""

    chave: str
    nome: str
    arquivo: str
    linha: int
    tipo: str


def _nos_de_import(arvore: ast.AST) -> tuple[ast.Import | ast.ImportFrom, ...]:
    """Os ``import`` e ``from … import`` da árvore, na ordem do ``ast.walk``."""
    return tuple(
        no for no in ast.walk(arvore) if isinstance(no, (ast.Import, ast.ImportFrom))
    )


@functools.cache
def _lido_do_texto(
    texto: str,
) -> tuple[ast.Module, tuple[ast.Import | ast.ImportFrom, ...]]:
    """A AST de um texto e os seus imports, lidos UMA vez por conteúdo — SÓ para leitura.

    O portão varre a mesma árvore dezenas de vezes (cada mordida refaz a varredura
    sobre uma cópia que difere em UM arquivo), e o ``ast.parse`` de 358 módulos e
    as três caminhadas por todos os nós atrás dos imports eram quase todo o preço
    de cada varredura. A chave é o TEXTO, nunca o caminho nem o mtime: o arquivo
    mordido tem outro texto e, logo, outra árvore.
    """
    arvore = ast.parse(texto)
    return arvore, _nos_de_import(arvore)


def _arvore(caminho: Path, *, mutavel: bool = False) -> ast.Module:
    """A árvore do arquivo; ``mutavel`` pede uma própria, que quem poda pode alterar."""
    texto = caminho.read_text(encoding="utf-8")
    if mutavel:
        return ast.parse(texto, filename=str(caminho))
    return _lido_do_texto(texto)[0]


def _arvore_e_imports(
    caminho: Path,
) -> tuple[ast.Module, tuple[ast.Import | ast.ImportFrom, ...]]:
    return _lido_do_texto(caminho.read_text(encoding="utf-8"))


def _modulos(raiz: Path) -> list[Path]:
    return sorted(p for p in raiz.rglob("*.py") if "__pycache__" not in p.parts)


def trechos_python_embutidos(roteiro: Path) -> list[str]:
    """Os corpos de heredoc que um roteiro de shell entrega ao Python, e o ``python -c`` de uma
    linha que importa o pacote."""
    try:
        texto = roteiro.read_text(encoding="utf-8", errors="ignore")
    except OSError:  # pragma: no cover
        return []
    linhas = texto.splitlines()
    trechos: list[str] = []
    indice = 0
    while indice < len(linhas):
        abertura = _HEREDOC_PYTHON.search(linhas[indice])
        indice += 1
        if abertura is None:
            continue
        delimitador = abertura.group(2)
        corpo: list[str] = []
        while indice < len(linhas) and linhas[indice].strip() != delimitador:
            corpo.append(linhas[indice])
            indice += 1
        indice += 1
        trechos.append(textwrap.dedent("\n".join(corpo)))
    trechos.extend(achado.group(1) for achado in _PYTHON_DE_UMA_LINHA.finditer(texto))
    return trechos


_PACOTE = "hefesto_dualsense4unix"


@dataclass(frozen=True)
class _Mapa:
    """A árvore lida UMA vez: módulos, AST, o que cada um define e reexporta."""

    modulos: dict[str, Path]
    arvores: dict[str, ast.Module]
    define: dict[str, frozenset[str]]
    reexporta: dict[str, dict[str, tuple[str, str]]]
    imports: dict[str, tuple[ast.Import | ast.ImportFrom, ...]]
    textos: dict[str, str] = field(default_factory=dict)


def _nome_de_modulo(alvo: Path, caminho: Path) -> str:
    partes = list(caminho.relative_to(alvo).with_suffix("").parts)
    if partes[-1] == "__init__":
        partes.pop()
    return ".".join([_PACOTE, *partes])


def _base_do_import(mapa: _Mapa, modulo: str, no: ast.ImportFrom) -> str:
    """A que módulo aponta o ``from ... import`` deste nó."""
    if no.level:
        partes = modulo.split(".")
        e_pacote = mapa.modulos[modulo].name == "__init__.py"
        base = partes if e_pacote else partes[:-1]
        if no.level > 1:
            base = base[: len(base) - (no.level - 1)]
        return ".".join([*base, no.module] if no.module else base)
    alvo = no.module or ""
    if alvo.split(".")[0] != _PACOTE and modulo in mapa.modulos:
        pai = (
            modulo
            if mapa.modulos[modulo].name == "__init__.py"
            else modulo.rsplit(".", 1)[0]
        )
        irmao = f"{pai}.{alvo}"
        if irmao in mapa.modulos:
            return irmao
    return alvo


def _mapear(alvo: Path) -> _Mapa:
    modulos = {_nome_de_modulo(alvo, p): p for p in _modulos(alvo)}
    textos = {nome: p.read_text(encoding="utf-8") for nome, p in modulos.items()}
    lidos = {nome: _lido_do_texto(texto) for nome, texto in textos.items()}
    arvores = {nome: lido[0] for nome, lido in lidos.items()}
    mapa = _Mapa(
        modulos, arvores, {}, {}, {nome: lido[1] for nome, lido in lidos.items()}, textos
    )
    for nome, arvore in arvores.items():
        definidos: set[str] = set()
        for no in arvore.body:
            if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                definidos.add(no.name)
            elif isinstance(no, ast.Assign):
                definidos |= {a.id for a in no.targets if isinstance(a, ast.Name)}
            elif isinstance(no, ast.AnnAssign) and isinstance(no.target, ast.Name):
                definidos.add(no.target.id)
        mapa.define[nome] = frozenset(definidos)
        reexporta: dict[str, tuple[str, str]] = {}
        for no in mapa.imports[nome]:
            if not isinstance(no, ast.ImportFrom):
                continue
            base = _base_do_import(mapa, nome, no)
            if base.split(".")[0] != _PACOTE:
                continue
            for apelido in no.names:
                if apelido.name != "*":
                    reexporta[apelido.asname or apelido.name] = (base, apelido.name)
        mapa.reexporta[nome] = reexporta
    return mapa


def _canonico(mapa: _Mapa, modulo: str, nome: str) -> tuple[str, str]:
    """Segue a cadeia de reexportação até o módulo que DEFINE o símbolo."""
    visto: set[tuple[str, str]] = set()
    while (
        modulo in mapa.modulos
        and nome not in mapa.define.get(modulo, frozenset())
        and (modulo, nome) not in visto
    ):
        visto.add((modulo, nome))
        proximo = mapa.reexporta.get(modulo, {}).get(nome)
        if proximo is None:
            break
        modulo, nome = proximo
    return modulo, nome


def _com_ancestrais(mapa: _Mapa, modulo: str) -> set[str]:
    """O módulo e os pacotes que o Python roda para chegar nele."""
    saida = {modulo}
    partes = modulo.split(".")
    for corte in range(1, len(partes)):
        pai = ".".join(partes[:corte])
        if pai in mapa.modulos:
            saida.add(pai)
    return saida


def _importados(mapa: _Mapa, modulo: str) -> set[str]:
    saida: set[str] = set()
    for no in mapa.imports[modulo]:
        if isinstance(no, ast.Import):
            for apelido in no.names:
                if apelido.name in mapa.modulos:
                    saida |= _com_ancestrais(mapa, apelido.name)
        elif isinstance(no, ast.ImportFrom):
            base = _base_do_import(mapa, modulo, no)
            if base in mapa.modulos:
                saida |= _com_ancestrais(mapa, base)
            for apelido in no.names:
                if f"{base}.{apelido.name}" in mapa.modulos:
                    saida |= _com_ancestrais(mapa, f"{base}.{apelido.name}")
    return saida


_Entrada = tuple[Literal["módulo"], str] | tuple[Literal["símbolo"], tuple[str, str]]
"""O que um nome local é: o módulo (pelo nome pleno) ou o símbolo (``(módulo, nome)``)."""


def _tabela_de_nomes(
    mapa: _Mapa,
    modulo: str,
    arvore: ast.AST,
    externo: bool = False,
    imports: tuple[ast.Import | ast.ImportFrom, ...] | None = None,
) -> dict[str, _Entrada]:
    """Nome local -> o módulo (``módulo``) ou o símbolo (``símbolo``) que ele é.

    ``imports`` são os nós de import já colhidos da MESMA árvore; sem eles, a
    árvore é caminhada aqui (é o caso das fontes de fora do pacote).
    """
    tabela: dict[str, _Entrada] = {}
    for no in _nos_de_import(arvore) if imports is None else imports:
        if isinstance(no, ast.Import):
            for apelido in no.names:
                if apelido.asname:
                    tabela[apelido.asname] = ("módulo", apelido.name)
                else:
                    raiz = apelido.name.split(".")[0]
                    tabela[raiz] = ("módulo", raiz)
        elif isinstance(no, ast.ImportFrom):
            base = (no.module or "") if externo else _base_do_import(mapa, modulo, no)
            for apelido in no.names:
                if apelido.name == "*":
                    continue
                chave = apelido.asname or apelido.name
                pleno = f"{base}.{apelido.name}"
                if pleno in mapa.modulos:
                    tabela[chave] = ("módulo", pleno)
                else:
                    tabela[chave] = ("símbolo", (base, apelido.name))
    return tabela


_GUARDADO_DA_EXTERNA: dict[int, tuple[ast.AST, _Cru, tuple[ast.Import | ast.ImportFrom, ...]]] = {}


def _guardado_da_externa(
    arvore: ast.AST,
) -> tuple[_Cru, tuple[ast.Import | ast.ImportFrom, ...]]:
    achado = _GUARDADO_DA_EXTERNA.get(id(arvore))
    if achado is None or achado[0] is not arvore:
        colhedor = _ColhedorCru()
        colhedor.visit(arvore)
        cru = _Cru(
            frozenset(colhedor.cargas),
            tuple(colhedor.cadeias),
            frozenset(colhedor.constantes),
            tuple(colhedor.de_imports),
        )
        achado = (arvore, cru, _nos_de_import(arvore))
        _GUARDADO_DA_EXTERNA[id(arvore)] = achado
    return achado[1], achado[2]


def _raizes_de_uma_fonte_externa(mapa: _Mapa, arvore: ast.AST) -> set[str]:
    """O que um roteiro de fora do pacote importa DELE — e vira raiz do alcance."""
    raizes: set[str] = set()
    for no in _guardado_da_externa(arvore)[1]:
        if isinstance(no, ast.Import):
            for apelido in no.names:
                if apelido.name in mapa.modulos:
                    raizes |= _com_ancestrais(mapa, apelido.name)
        elif isinstance(no, ast.ImportFrom):
            base = no.module or ""
            if base in mapa.modulos:
                raizes |= _com_ancestrais(mapa, base)
            for apelido in no.names:
                if f"{base}.{apelido.name}" in mapa.modulos:
                    raizes |= _com_ancestrais(mapa, f"{base}.{apelido.name}")
    return raizes


def _fecho_de_import(mapa: _Mapa, raizes: set[str]) -> set[str]:
    alcancados: set[str] = set()
    fila = list(raizes)
    while fila:
        modulo = fila.pop()
        if modulo in alcancados:
            continue
        alcancados.add(modulo)
        fila.extend(o for o in _importados(mapa, modulo) if o not in alcancados)
    return alcancados


@dataclass(frozen=True)
class _Contexto:
    """O que é preciso para resolver um nome ao MÓDULO que o define."""

    mapa: _Mapa
    modulo: str
    tabela: dict[str, _Entrada]
    definidos: frozenset[str]


class _Referencias(ast.NodeVisitor):
    """Nomes ALCANÇADOS por um trecho de código, em três coleções."""

    def __init__(self, contexto: _Contexto | None = None) -> None:
        self.nomes: set[str] = set()
        self.resolvidas: set[tuple[str, str]] = set()
        self.planas: set[str] = set()
        self._ctx = contexto
        self._docstrings: set[int] = set()

    def _marcar_docstring(self, no: ast.AST) -> None:
        corpo = getattr(no, "body", None)
        if not corpo:
            return
        primeiro = corpo[0]
        if (
            isinstance(primeiro, ast.Expr)
            and isinstance(primeiro.value, ast.Constant)
            and isinstance(primeiro.value.value, str)
        ):
            self._docstrings.add(id(primeiro.value))

    def visit_Module(self, no: ast.Module) -> None:
        self._marcar_docstring(no)
        self.generic_visit(no)

    def visit_FunctionDef(self, no: ast.FunctionDef) -> None:
        self._marcar_docstring(no)
        self.generic_visit(no)

    def visit_AsyncFunctionDef(self, no: ast.AsyncFunctionDef) -> None:
        self._marcar_docstring(no)
        self.generic_visit(no)

    def visit_ClassDef(self, no: ast.ClassDef) -> None:
        self._marcar_docstring(no)
        self.generic_visit(no)

    def visit_Assign(self, no: ast.Assign) -> None:
        if any(isinstance(a, ast.Name) and a.id == "__all__" for a in no.targets):
            return
        self.generic_visit(no)

    def visit_Name(self, no: ast.Name) -> None:
        if not isinstance(no.ctx, ast.Load):
            return
        self.nomes.add(no.id)
        if self._ctx is None:
            return
        entrada = self._ctx.tabela.get(no.id)
        if entrada is not None and entrada[0] == "símbolo":
            modulo, nome = entrada[1]
            self.resolvidas.add(_canonico(self._ctx.mapa, modulo, nome))
        elif no.id in self._ctx.definidos:
            self.resolvidas.add((self._ctx.modulo, no.id))

    def visit_Attribute(self, no: ast.Attribute) -> None:
        if isinstance(no.ctx, ast.Load):
            self.nomes.add(no.attr)
            if self._ctx is not None and not self._resolve_atributo(no):
                self.planas.add(no.attr)
        self.generic_visit(no)

    def _resolve_atributo(self, no: ast.Attribute) -> bool:
        assert self._ctx is not None
        partes: list[str] = []
        atual: ast.expr = no
        while isinstance(atual, ast.Attribute):
            partes.append(atual.attr)
            atual = atual.value
        if not isinstance(atual, ast.Name):
            return False
        partes.append(atual.id)
        partes.reverse()
        entrada = self._ctx.tabela.get(partes[0])
        if entrada is None or entrada[0] != "módulo":
            return False
        alvo = ".".join([str(entrada[1]), *partes[1:-1]])
        if alvo not in self._ctx.mapa.modulos:
            return False
        self.resolvidas.add(_canonico(self._ctx.mapa, alvo, partes[-1]))
        return True

    def visit_ImportFrom(self, no: ast.ImportFrom) -> None:
        if self._ctx is not None:
            base = _base_do_import(self._ctx.mapa, self._ctx.modulo, no)
            if base in self._ctx.mapa.modulos:
                for apelido in no.names:
                    if apelido.name == "*":
                        continue
                    if f"{base}.{apelido.name}" in self._ctx.mapa.modulos:
                        continue
                    self.resolvidas.add(
                        _canonico(self._ctx.mapa, base, apelido.name)
                    )
        self.generic_visit(no)

    def visit_alias(self, no: ast.alias) -> None:
        self.nomes.add(no.name.rsplit(".", 1)[-1])
        if no.asname:
            self.nomes.add(no.asname)

    def visit_Expr(self, no: ast.Expr) -> None:
        if isinstance(no.value, ast.Constant) and isinstance(no.value.value, str):
            return
        self.generic_visit(no)

    def visit_Constant(self, no: ast.Constant) -> None:
        if isinstance(no.value, str) and id(no) not in self._docstrings:
            self.nomes.add(no.value.strip())
            self.planas.add(no.value.strip())


def _refs(no: ast.AST) -> set[str]:
    visitante = _Referencias()
    visitante.visit(no)
    return visitante.nomes


@dataclass(frozen=True)
class _Cru:
    """O que um nó de topo cita, SEM resolver nada contra o mapa.

    O visitante inteiro pagava a caminhada pela árvore de cada módulo alcançado em CADA varredura
    (trinta e uma por corrida, 3,5 s cada), mas o que ele colhe do nó só depende do texto. A
    caminhada fica guardada por conteúdo; o que depende do mapa (a tabela de nomes, a cadeia de
    reexportações) se resolve depois, sobre estes conjuntos pequenos.
    """

    cargas: frozenset[str]
    cadeias: tuple[tuple[tuple[str, ...] | None, str], ...]
    constantes: frozenset[str]
    de_imports: tuple[ast.ImportFrom, ...]


class _ColhedorCru(_Referencias):
    """O mesmo percurso do `_Referencias`, anotando em vez de resolver."""

    def __init__(self) -> None:
        super().__init__(None)
        self.cargas: set[str] = set()
        self.cadeias: list[tuple[tuple[str, ...] | None, str]] = []
        self.constantes: set[str] = set()
        self.de_imports: list[ast.ImportFrom] = []

    def visit_Name(self, no: ast.Name) -> None:
        if isinstance(no.ctx, ast.Load):
            self.cargas.add(no.id)

    def visit_Attribute(self, no: ast.Attribute) -> None:
        if isinstance(no.ctx, ast.Load):
            partes: list[str] = []
            atual: ast.expr = no
            while isinstance(atual, ast.Attribute):
                partes.append(atual.attr)
                atual = atual.value
            if isinstance(atual, ast.Name):
                partes.append(atual.id)
                partes.reverse()
                self.cadeias.append((tuple(partes), no.attr))
            else:
                self.cadeias.append((None, no.attr))
        self.generic_visit(no)

    def visit_ImportFrom(self, no: ast.ImportFrom) -> None:
        self.de_imports.append(no)
        self.generic_visit(no)

    def visit_Constant(self, no: ast.Constant) -> None:
        if isinstance(no.value, str) and id(no) not in self._docstrings:
            self.constantes.add(no.value.strip())


@functools.cache
def _crus_do_texto(texto: str) -> tuple[_Cru, ...]:
    """Um `_Cru` por nó de topo do módulo, lido UMA vez por conteúdo."""
    crus = []
    for no in _lido_do_texto(texto)[0].body:
        colhedor = _ColhedorCru()
        colhedor.visit(no)
        crus.append(
            _Cru(
                frozenset(colhedor.cargas),
                tuple(colhedor.cadeias),
                frozenset(colhedor.constantes),
                tuple(colhedor.de_imports),
            )
        )
    return tuple(crus)


def _resolver_cru(
    cru: _Cru, contexto: _Contexto
) -> tuple[set[tuple[str, str]], set[str]]:
    """O que o `_Referencias(contexto)` daria para o mesmo nó: as resolvidas e as planas."""
    mapa, tabela = contexto.mapa, contexto.tabela
    resolvidas: set[tuple[str, str]] = set()
    planas = set(cru.constantes)
    for nome in cru.cargas:
        entrada = tabela.get(nome)
        if entrada is not None and entrada[0] == "símbolo":
            modulo, simbolo = entrada[1]
            resolvidas.add(_canonico(mapa, modulo, simbolo))
        elif nome in contexto.definidos:
            resolvidas.add((contexto.modulo, nome))
    for partes, atributo in cru.cadeias:
        entrada = tabela.get(partes[0]) if partes else None
        if partes and entrada is not None and entrada[0] == "módulo":
            alvo = ".".join([entrada[1], *partes[1:-1]])
            if alvo in mapa.modulos:
                resolvidas.add(_canonico(mapa, alvo, partes[-1]))
                continue
        planas.add(atributo)
    for no in cru.de_imports:
        base = _base_do_import(mapa, contexto.modulo, no)
        if base not in mapa.modulos:
            continue
        for apelido in no.names:
            if apelido.name == "*" or f"{base}.{apelido.name}" in mapa.modulos:
                continue
            resolvidas.add(_canonico(mapa, base, apelido.name))
    return resolvidas, planas


def _entregue_a_framework(no: ast.AST) -> bool:
    """O símbolo é decorado por algo que passa a ser o chamador dele?"""
    for decorador in getattr(no, "decorator_list", []):
        alvo = decorador.func if isinstance(decorador, ast.Call) else decorador
        nome = (
            alvo.attr
            if isinstance(alvo, ast.Attribute)
            else alvo.id
            if isinstance(alvo, ast.Name)
            else ""
        )
        if nome in _DECORADORES_DE_FRAMEWORK:
            return True
    return False


def _candidatas(mapa: _Mapa, alvo: Path) -> list[tuple[Promessa, str, int]]:
    """As promessas públicas da árvore, com o módulo e a posição de cada uma."""
    saida: list[tuple[Promessa, str, int]] = []
    for modulo, arvore in mapa.arvores.items():
        relativo = mapa.modulos[modulo].relative_to(alvo).as_posix()
        for indice, no in enumerate(arvore.body):
            if not isinstance(
                no, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
            ):
                continue
            if no.name.startswith("_") or _entregue_a_framework(no):
                continue
            saida.append(
                (
                    Promessa(
                        chave=f"{relativo}::{no.name}",
                        nome=no.name,
                        arquivo=relativo,
                        linha=no.lineno,
                        tipo="class" if isinstance(no, ast.ClassDef) else "def",
                    ),
                    modulo,
                    indice,
                )
            )
    return saida


def _flags_de_ensaio(arvore: ast.AST) -> frozenset[str]:
    """As flags de linha de comando que o próprio arquivo declara."""
    flags: set[str] = set()
    for no in ast.walk(arvore):
        if not isinstance(no, ast.Call):
            continue
        alvo = no.func
        if not (isinstance(alvo, ast.Attribute) and alvo.attr == "add_argument"):
            continue
        for argumento in no.args:
            if (
                isinstance(argumento, ast.Constant)
                and isinstance(argumento.value, str)
                and argumento.value.startswith("--")
            ):
                flags.add(argumento.value[2:].replace("-", "_"))
    return frozenset(flags)


def _lado_de_ensaio(no: ast.If, flags: frozenset[str]) -> str | None:
    """Que metade deste ``if`` só roda no ENSAIO — ``body``, ``orelse``, ou nada."""
    teste: ast.expr = no.test
    negado = False
    if isinstance(teste, ast.UnaryOp) and isinstance(teste.op, ast.Not):
        teste = teste.operand
        negado = True
    nome: str | None = None
    if isinstance(teste, ast.Attribute):
        nome = teste.attr
    elif isinstance(teste, ast.Name):
        nome = teste.id
    if nome is None or nome not in flags:
        return None
    return "orelse" if negado else "body"


def _podar_o_ensaio(arvore: ast.Module) -> tuple[ast.Module, list[ast.AST]]:
    """A árvore da ponte SEM os pedaços que só o ensaio roda."""
    flags = _flags_de_ensaio(arvore)
    podados: list[ast.AST] = []
    for no in ast.walk(arvore):
        if not isinstance(no, ast.If):
            continue
        lado = _lado_de_ensaio(no, flags)
        if lado == "body":
            podados.extend(no.body)
            no.body = [ast.Pass()]
        elif lado == "orelse" and no.orelse:
            podados.extend(no.orelse)
            no.orelse = []
    citados_pelo_ensaio: set[str] = set()
    for no in podados:
        citados_pelo_ensaio |= _refs(no)
    while True:
        vivos = _refs(arvore)
        alvo = next(
            (
                (corpo, indice, definicao)
                for corpo, indice, definicao in _definicoes_de_funcao(arvore)
                if definicao.name in citados_pelo_ensaio
                and definicao.name not in vivos
            ),
            None,
        )
        if alvo is None:
            return arvore, podados
        corpo, indice, definicao = alvo
        corpo[indice] = ast.Pass()
        podados.append(definicao)
        citados_pelo_ensaio |= _refs(definicao)


def _definicoes_de_funcao(
    arvore: ast.Module,
) -> list[tuple[list[ast.stmt], int, ast.FunctionDef | ast.AsyncFunctionDef]]:
    """Toda função do módulo e da classe, com o corpo e o índice que a seguram."""
    saida: list[tuple[list[ast.stmt], int, ast.FunctionDef | ast.AsyncFunctionDef]] = []
    for indice, no in enumerate(arvore.body):
        if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef)):
            saida.append((arvore.body, indice, no))
        elif isinstance(no, ast.ClassDef):
            for posicao, membro in enumerate(no.body):
                if isinstance(membro, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    saida.append((no.body, posicao, membro))
    return saida


def pontes_vivas(raiz_do_projeto: Path | None = None) -> dict[str, Path]:
    """Os arquivos da ponte da interface nova — o fecho a partir da BOCA."""
    base = _RAIZ if raiz_do_projeto is None else raiz_do_projeto
    pasta = base / _PASTA_DA_PONTE
    boca = base / _PILOTO_DA_INTERFACE_NOVA
    if not boca.is_file():
        return {}
    vizinhos = {
        p.stem: p for p in sorted(pasta.glob("*.py")) if "__pycache__" not in p.parts
    }
    achados: dict[str, Path] = {}
    fila = [boca.stem]
    while fila:
        nome = fila.pop()
        if nome in achados or nome not in vizinhos:
            continue
        caminho = vizinhos[nome]
        try:
            _arvore_da_ponte, imports_da_ponte = _arvore_e_imports(caminho)
        except (OSError, SyntaxError):  # pragma: no cover
            continue
        achados[nome] = caminho
        for no in imports_da_ponte:
            if isinstance(no, ast.Import):
                fila.extend(a.name for a in no.names if a.name in vizinhos)
            elif isinstance(no, ast.ImportFrom):
                if no.module in vizinhos:
                    fila.append(no.module)
                elif (no.module or "").startswith(_MODULO_DA_PONTE):
                    resto = (no.module or "")[len(_MODULO_DA_PONTE):].lstrip(".")
                    if resto in vizinhos:
                        fila.append(resto)
                    else:
                        fila.extend(a.name for a in no.names if a.name in vizinhos)
    return achados


def _fontes_externas(
    raiz_do_projeto: Path, *, podar_o_ensaio: bool = True
) -> list[tuple[str, ast.Module]]:
    """O Python que roda de FORA do pacote: os heredocs, e a ponte da interface.

    Os textos são lidos a cada chamada (a cópia mordida difere em UM arquivo), mas
    a AST e a poda saem do cache por CONTEÚDO: quem consome só LÊ essas árvores.
    """
    textos: list[tuple[str, str, str]] = []
    for roteiro in _ROTEIROS_DE_PRODUCAO:
        caminho = raiz_do_projeto / roteiro
        if not caminho.is_file():
            continue
        for indice, trecho in enumerate(trechos_python_embutidos(caminho)):
            textos.append(("heredoc", f"{roteiro}#heredoc{indice}", trecho))
    for fonte in _LANCADORES:
        caminho = raiz_do_projeto / fonte
        if not caminho.is_file():
            continue
        try:
            textos.append(("lancador", fonte, caminho.read_text(encoding="utf-8")))
        except OSError:  # pragma: no cover
            continue
    for nome, caminho in sorted(pontes_vivas(raiz_do_projeto).items()):
        try:
            texto = caminho.read_text(encoding="utf-8")
            textos.append(("ponte", f"{_PASTA_DA_PONTE}/{nome}.py", texto))
        except OSError:  # pragma: no cover
            continue
    return list(_fontes_externas_do_texto(tuple(textos), podar_o_ensaio))


@functools.cache
def _fontes_externas_do_texto(
    textos: tuple[tuple[str, str, str], ...], podar_o_ensaio: bool
) -> tuple[tuple[str, ast.Module], ...]:
    saida: list[tuple[str, ast.Module]] = []
    for tipo, rotulo, texto in textos:
        try:
            if tipo == "heredoc":
                saida.append((rotulo, ast.parse(texto)))
            elif tipo == "lancador":
                saida.append((rotulo, _lido_do_texto(texto)[0]))
            else:
                arvore = ast.parse(texto, filename=rotulo)
                if podar_o_ensaio:
                    arvore, _podados = _podar_o_ensaio(arvore)
                saida.append((rotulo, arvore))
        except SyntaxError:  # pragma: no cover
            continue
    return tuple(saida)


def modulos_alcancados(raiz: Path | None = None) -> set[str]:
    """Os módulos que o produto de fato roda, a partir de ``_PONTOS_DE_ENTRADA``."""
    alvo = _SRC if raiz is None else raiz
    mapa = _mapear(alvo)
    raiz_do_projeto = _RAIZ if raiz is None else raiz.parents[1]
    raizes: set[str] = set()
    for entrada in _PONTOS_DE_ENTRADA:
        caminho = alvo / entrada
        if caminho.is_file():
            raizes |= _com_ancestrais(mapa, _nome_de_modulo(alvo, caminho))
    for _rotulo, arvore in _fontes_externas(raiz_do_projeto):
        raizes |= _raizes_de_uma_fonte_externa(mapa, arvore)
    return _fecho_de_import(mapa, raizes)


def promessas_sem_caminho(
    raiz: Path | None = None, *, podar_o_ensaio: bool = True
) -> dict[str, Promessa]:
    """Funções e classes públicas de módulo que nada em produção alcança."""
    alvo = _SRC if raiz is None else raiz
    mapa = _mapear(alvo)
    raiz_do_projeto = _RAIZ if raiz is None else raiz.parents[1]
    externas = _fontes_externas(raiz_do_projeto, podar_o_ensaio=podar_o_ensaio)

    raizes: set[str] = set()
    for entrada in _PONTOS_DE_ENTRADA:
        caminho = alvo / entrada
        if caminho.is_file():
            raizes |= _com_ancestrais(mapa, _nome_de_modulo(alvo, caminho))
    for _rotulo, arvore in externas:
        raizes |= _raizes_de_uma_fonte_externa(mapa, arvore)
    alcancados = _fecho_de_import(mapa, raizes)

    refs_por_no: list[tuple[str, int, set[tuple[str, str]]]] = []
    planas: set[str] = set()
    for modulo in alcancados:
        arvore = mapa.arvores[modulo]
        contexto = _Contexto(
            mapa,
            modulo,
            _tabela_de_nomes(mapa, modulo, arvore, imports=mapa.imports[modulo]),
            mapa.define[modulo],
        )
        for indice, cru in enumerate(_crus_do_texto(mapa.textos[modulo])):
            resolvidas, planas_do_no = _resolver_cru(cru, contexto)
            refs_por_no.append((modulo, indice, resolvidas))
            planas |= planas_do_no
    for rotulo, arvore in externas:
        modulo_da_ponte = ""
        if rotulo.endswith(".py") and "#heredoc" not in rotulo:
            caminho = raiz_do_projeto / rotulo
            if caminho.is_file():
                with contextlib.suppress(ValueError):
                    modulo_da_ponte = _nome_de_modulo(alvo, caminho)
        if modulo_da_ponte and modulo_da_ponte in mapa.arvores:
            contexto = _Contexto(
                mapa, modulo_da_ponte,
                _tabela_de_nomes(mapa, modulo_da_ponte, arvore),
                mapa.define[modulo_da_ponte],
            )
        else:
            contexto = _Contexto(
                mapa, rotulo, _tabela_de_nomes(mapa, rotulo, arvore, externo=True),
                frozenset(),
            )
        resolvidas_da_externa, planas_da_externa = _resolver_cru(
            _guardado_da_externa(arvore)[0], contexto
        )
        refs_por_no.append((rotulo, -1, resolvidas_da_externa))
        planas |= planas_da_externa

    ponte_viva = pontes_vivas(raiz_do_projeto)
    ensaio_do_desenho: set[str] = set()
    if ponte_viva:
        pasta_da_ponte = raiz_do_projeto / _PASTA_DA_PONTE
        if pasta_da_ponte.is_dir():
            ensaio_do_desenho = {
                p.relative_to(alvo).as_posix()
                for p in pasta_da_ponte.glob("*.py")
                if p.stem not in ponte_viva
            }

    citantes: dict[tuple[str, str], set[tuple[str, int]]] = {}
    for onde, posicao, refs in refs_por_no:
        for referencia in refs:
            citantes.setdefault(referencia, set()).add((onde, posicao))

    orfas: dict[str, Promessa] = {}
    for promessa, modulo, indice in _candidatas(mapa, alvo):
        if promessa.arquivo in ensaio_do_desenho:
            continue
        se_alcanca = (modulo, promessa.nome)
        if citantes.get(se_alcanca, set()) - {(modulo, indice)}:
            continue
        if promessa.nome in planas:
            continue
        orfas[promessa.chave] = promessa
    return orfas


def _regua_plana(raiz: Path) -> set[str]:
    """A régua de ATÉ 21/08/2026, viva só para as mordidas mostrarem a troca."""
    refs_por_no: list[tuple[Path, int, set[str]]] = []
    candidatas: list[tuple[str, Path, int]] = []
    for caminho in _modulos(raiz):
        arvore = _arvore(caminho)
        for indice, no in enumerate(arvore.body):
            refs_por_no.append((caminho, indice, _refs(no)))
            if not isinstance(
                no, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
            ):
                continue
            if no.name.startswith("_") or _entregue_a_framework(no):
                continue
            relativo = caminho.relative_to(raiz).as_posix()
            candidatas.append((f"{relativo}::{no.name}", caminho, indice))
    citantes: dict[str, set[tuple[Path, int]]] = {}
    for arquivo, posicao, refs in refs_por_no:
        for ref in refs:
            citantes.setdefault(ref, set()).add((arquivo, posicao))
    orfas: set[str] = set()
    for chave, caminho, indice in candidatas:
        nome = chave.split("::", 1)[1]
        if not citantes.get(nome, set()) - {(caminho, indice)}:
            orfas.add(chave)
    return orfas


_ENV = re.compile(r"""["'](HEFESTO_[A-Z0-9_]+)["']""")

_ESCRITA_DE_AMBIENTE = (
    r"(?:^|[;&|(]|\bexport\s+|\benv\s+)\s*{nome}=",
    r"^\s*Environment=\"?{nome}=",
    r"""/a\\?\s*Environment=\"?{nome}=""",
    r"""\[\s*["']{nome}["']\s*\]\s*=[^=]""",
    r"""(?:setdefault|putenv)\(\s*["']{nome}["']""",
)


def _sem_comentario(texto: str) -> str:
    """Descarta linhas de comentário — shell, INI e Python usam todos ``#``."""
    return "\n".join(
        linha for linha in texto.splitlines() if not linha.lstrip().startswith("#")
    )


def interruptores_lidos_em_src(raiz: Path | None = None) -> dict[str, str]:
    """``env -> 'arquivo:linha'`` de toda ``HEFESTO_*`` que ``src/`` lê."""
    alvo = _SRC if raiz is None else raiz
    achados: dict[str, str] = {}
    for caminho in _modulos(alvo):
        texto = caminho.read_text(encoding="utf-8")
        for correspondencia in _ENV.finditer(_sem_comentario(texto)):
            achados.setdefault(
                correspondencia.group(1),
                f"{caminho.relative_to(alvo).as_posix()}",
            )
    return achados


@functools.cache
def _texto_sem_comentario(arquivo: Path) -> str | None:
    """O arquivo sem comentários, lido UMA vez por caminho."""
    try:
        return _sem_comentario(arquivo.read_text(encoding="utf-8", errors="ignore"))
    except OSError:
        return None


_PASTAS_DE_ARTEFATO = frozenset(
    {"target", "build", "dist", "node_modules", ".git", "__pycache__", ".venv"}
)


def _arquivos_de_porta(caminho: Path) -> list[Path]:
    """Os arquivos de FONTE de uma porta — sem o que o build deixou para trás."""
    if caminho.is_file():
        return [caminho]
    if not caminho.is_dir():
        return []
    return [
        p
        for p in caminho.rglob("*")
        if p.is_file() and not (_PASTAS_DE_ARTEFATO & set(p.relative_to(caminho).parts))
    ]


def portas_que_ligam(env: str, raiz: Path | None = None) -> list[str]:
    """Quais portas ESCREVEM este interruptor. Basta uma para a promessa valer."""
    base_do_projeto = _RAIZ if raiz is None else raiz
    encontradas: list[str] = []
    for porta, lugares in _PORTAS_DE_AMBIENTE.items():
        for lugar in lugares:
            caminho = base_do_projeto / lugar
            arquivos = _arquivos_de_porta(caminho)
            for arquivo in arquivos:
                texto = _texto_sem_comentario(arquivo)
                if texto is None:  # pragma: no cover
                    continue
                if env not in texto:
                    continue
                if any(
                    re.search(molde.format(nome=re.escape(env)), texto, re.MULTILINE)
                    for molde in _ESCRITA_DE_AMBIENTE
                ):
                    encontradas.append(porta)
                    break
            if porta in encontradas:
                break
    return encontradas


def _promessas_publicas_por_chave(raiz: Path | None = None) -> set[str]:
    """Todas as chaves de promessa pública — o denominador da varredura."""
    alvo = _SRC if raiz is None else raiz
    chaves: set[str] = set()
    for caminho in _modulos(alvo):
        for no in _arvore(caminho).body:
            if not isinstance(
                no, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
            ):
                continue
            if no.name.startswith("_") or _entregue_a_framework(no):
                continue
            chaves.add(f"{caminho.relative_to(alvo).as_posix()}::{no.name}")
    return chaves


_DATA = re.compile(r"\b\d{2}/\d{2}/\d{4}\b")

_RAZAO_MINIMA = 120


def _razoes_mal_escritas(registro: dict[str, str], rotulo: str) -> list[str]:
    """TODA razão de um registro que não diz onde o caminho se perde."""
    queixas: list[str] = []
    for chave, razao in registro.items():
        if len(razao) <= _RAZAO_MINIMA:
            queixas.append(
                f"a razão de {chave!r} em {rotulo} tem {len(razao)} caracteres "
                f"e não diz onde o caminho se perde: {razao!r}"
            )
        if not _DATA.search(razao):
            queixas.append(f"a razão de {chave!r} em {rotulo} não tem data.")
    return queixas


def _confere_razoes(*registros: tuple[str, dict[str, str]]) -> None:
    """As razões de TODOS os registros passados, numa acusação só."""
    queixas = [
        queixa
        for rotulo, registro in registros
        for queixa in _razoes_mal_escritas(registro, rotulo)
    ]
    assert not queixas, (
        "há razões que não sustentam a isenção que carregam "
        f"({len(queixas)} em {len(registros)} registro(s)):\n"
        + "\n".join(f"  - {q}" for q in queixas)
        + "\nESCREVA o endereço (arquivo:linha), o que fecharia a lacuna, e a "
        "data da medição (DD/MM/AAAA). Razão curta é uma isenção fingindo ser "
        "decisão; lacuna sem idade vira paisagem."
    )


def _registros_de_promessa() -> tuple[tuple[str, dict[str, str]], ...]:
    """Os dois registros de classificação de promessa pública."""
    return (
        ("_NAO_E_PROMESSA", _NAO_E_PROMESSA),
        ("_SEM_CAMINHO_HOJE", _SEM_CAMINHO_HOJE),
    )


class TestTodoInterruptorTemMao:
    """Uma env que o produto lê promete que algo pode ser ligado."""

    def test_todo_interruptor_lido_esta_classificado(self) -> None:
        """Chave nova sem classificação reprova por ESTAR SEM CLASSIFICAÇÃO."""
        lidas = set(interruptores_lidos_em_src())
        classificadas = set(_INSTRUMENTO_DE_AMBIENTE) | set(_PROMESSA_DE_AMBIENTE)
        novas = sorted(lidas - classificadas)
        assert not novas, (
            f"interruptor de ambiente sem classificação: {novas}\n"
            "DECIDA o que ele é e escreva no conjunto certo deste arquivo, "
            "COM a razão e a data:\n"
            "  _INSTRUMENTO_DE_AMBIENTE — chave de teste, diagnóstico ou "
            "calibração, que ninguém liga em produção;\n"
            "  _PROMESSA_DE_AMBIENTE    — chave que abre uma feature de quem usa, e "
            "então precisa de quem a vire."
        )

    def test_nenhuma_classificacao_cita_chave_que_sumiu(self) -> None:
        """Chave apagada de ``src/`` não pode deixar classificação órfã."""
        lidas = set(interruptores_lidos_em_src())
        fantasmas = sorted(
            (set(_INSTRUMENTO_DE_AMBIENTE) | set(_PROMESSA_DE_AMBIENTE)) - lidas
        )
        assert not fantasmas, (
            f"estas chaves estão classificadas e `src/` não as lê mais: "
            f"{fantasmas}\nAPAGUE a entrada — a classificação é do que existe."
        )

    def test_nenhuma_chave_esta_nos_dois_conjuntos(self) -> None:
        """Instrumento e promessa são exclusivos; estar nos dois é não decidir."""
        ambos = sorted(set(_INSTRUMENTO_DE_AMBIENTE) & set(_PROMESSA_DE_AMBIENTE))
        assert not ambos, (
            f"estas chaves estão classificadas como instrumento E como "
            f"promessa: {ambos}\nESCOLHA uma. Uma chave que é as duas coisas é "
            "uma chave cujo dono ninguém decidiu."
        )

    def test_toda_promessa_de_ambiente_tem_quem_a_ligue(self) -> None:
        """Uma feature que quem usa pode querer, e alguma porta que a vire."""
        sem_mao = sorted(
            env
            for env in _PROMESSA_DE_AMBIENTE
            if env not in _SEM_MAO_HOJE
            and env not in _MAO_FORA_DO_AMBIENTE
            and not portas_que_ligam(env)
        )
        assert not sem_mao, (
            f"estas chaves abrem uma feature de quem usa e NADA no produto as liga: "
            f"{sem_mao}\n"
            "LIGUE por UMA porta, a que fizer sentido para esta feature:\n"
            "  - `Environment=` na unit de `assets/`, se é para valer sempre;\n"
            "  - `install.sh` ou o empacotamento, se é escolha da instalação;\n"
            "  - um interruptor na janela, se é escolha de quem usa.\n"
            "UMA basta. Este portão nunca exige as duas — a conjunção "
            "'install E GUI' é falsa para quase toda a dívida desta casa.\n"
            "Se a mão existe mas não é a env (um flag de disco, um campo de "
            "config), declare o companheiro em `_MAO_FORA_DO_AMBIENTE`.\n"
            "Se ainda não é hora, declare a lacuna em `_SEM_MAO_HOJE`, com a "
            "razão, a data e o endereço de onde o caminho se perde."
        )

    def test_o_companheiro_declarado_existe_e_nao_e_ele_proprio_uma_lacuna(
        self,
    ) -> None:
        """Companheiro é escape, e todo escape precisa de guarda."""
        publicas = _promessas_publicas_por_chave()
        soltas = promessas_sem_caminho()
        for env, (companheiro, _razao) in _MAO_FORA_DO_AMBIENTE.items():
            assert companheiro in publicas, (
                f"{env} declara ser ligada por {companheiro!r}, que não existe "
                "mais como símbolo público em `src/`.\n"
                "ATUALIZE o endereço do companheiro, ou mova a chave para "
                "`_SEM_MAO_HOJE` — a feature ficou sem mão de novo."
            )
            assert companheiro not in soltas, (
                f"{env} declara ser ligada por {companheiro!r}, e "
                f"{companheiro!r} é ele mesmo uma promessa sem caminho: nada em "
                "produção o chama.\nA mão declarada não segura nada. Ou fie o "
                "companheiro, ou mova a chave para `_SEM_MAO_HOJE`."
            )

    def test_as_lacunas_de_ambiente_ainda_sao_lacunas(self) -> None:
        """Chave declarada sem mão que GANHOU mão tem de perder a lápide."""
        curadas = sorted(env for env in _SEM_MAO_HOJE if portas_que_ligam(env))
        assert not curadas, (
            f"estas chaves estão declaradas como lacuna e JÁ TÊM quem as "
            f"ligue: {curadas}\nAPAGUE a entrada de `_SEM_MAO_HOJE`. A cura "
            "chegou e a lápide ficou — é assim que um registro honesto vira "
            "mentira."
        )

    def test_toda_lacuna_de_ambiente_e_promessa_declarada(self) -> None:
        """Não se declara lacuna de uma chave que ninguém chamou de promessa."""
        estranhas = sorted(set(_SEM_MAO_HOJE) - set(_PROMESSA_DE_AMBIENTE))
        assert not estranhas, (
            f"estas chaves têm lacuna declarada e não estão em "
            f"`_PROMESSA_DE_AMBIENTE`: {estranhas}"
        )

    def test_as_razoes_de_ambiente_nao_envelhecem_caladas(self) -> None:
        """Toda razão de ambiente é longa e datada — as quatro famílias."""
        _confere_razoes(
            ("_INSTRUMENTO_DE_AMBIENTE", _INSTRUMENTO_DE_AMBIENTE),
            ("_PROMESSA_DE_AMBIENTE", _PROMESSA_DE_AMBIENTE),
            ("_SEM_MAO_HOJE", _SEM_MAO_HOJE),
            (
                "_MAO_FORA_DO_AMBIENTE",
                {
                    env: razao
                    for env, (_alvo, razao) in _MAO_FORA_DO_AMBIENTE.items()
                },
            ),
        )


class TestTodaPromessaPublicaTemCaminho:
    """O produto promete que isto faz algo — e existe por onde chegar nisto?"""

    def test_toda_promessa_solta_esta_classificada(self) -> None:
        """O caso que importa: o portão existe para pegar a PRÓXIMA."""
        soltas = set(promessas_sem_caminho())
        declaradas = set(_NAO_E_PROMESSA) | set(_SEM_CAMINHO_HOJE)
        novas = sorted(soltas - declaradas)
        assert not novas, (
            "estas promessas públicas não têm chamador em produção e ninguém "
            "disse o que são:\n  "
            + "\n  ".join(novas)
            + "\n"
            "Nenhum módulo ALCANÇADO a partir de `_PONTOS_DE_ENTRADA` a "
            "cita, nem o Python embutido nos heredocs de "
            "`install.sh`/`uninstall.sh`. `tests/` e `scripts/` NÃO contam — "
            "foi assim que 52 das 60 curas desta lista ficaram parecendo "
            "entregues.\n"
            "FAÇA UMA das quatro:\n"
            "  1. FIE — chame de onde o produto passa, e o defeito acaba;\n"
            "  2. APAGUE — se outro caminho já a substituiu, é resto;\n"
            "  3. DECLARE em `_NAO_E_PROMESSA` — se não é promessa ao produto "
            "(instrumento de teste, ferramenta de diagnóstico, lápide com nota "
            "datada). A razão tem de CITAR a evidência: o docstring que diz "
            "isso, a nota datada, o script irmão;\n"
            "  4. DECLARE em `_SEM_CAMINHO_HOJE` — se é promessa e o caminho "
            "ainda não existe. A razão tem de dizer onde o caminho se perde e "
            "o que o fecharia.\n"
            "Declarar é honesto e este portão não castiga honestidade. Ele só "
            "não deixa a lápide envelhecer calada."
        )

    def test_nenhuma_declaracao_cita_simbolo_que_nao_existe(self) -> None:
        """Registro que cita símbolo apagado é cemitério, não registro."""
        publicas = _promessas_publicas_por_chave()
        fantasmas = [
            f"{rotulo}: {chave}"
            for rotulo, registro in _registros_de_promessa()
            for chave in sorted(set(registro) - publicas)
        ]
        assert not fantasmas, (
            f"há {len(fantasmas)} declaração(ões) citando símbolo que não "
            "existe mais como promessa pública de módulo:\n"
            + "\n".join(f"  - {f}" for f in fantasmas)
            + "\nAPAGUE a entrada (o símbolo saiu da árvore), ou corrija o "
            "endereço se ele só mudou de arquivo."
        )

    def test_nenhuma_lapide_sobreviveu_a_propria_cura(self) -> None:
        """O dia em que o caminho nasce é o dia de apagar a entrada."""
        soltas = set(promessas_sem_caminho())
        curadas = [
            f"{rotulo}: {chave}"
            for rotulo, registro in _registros_de_promessa()
            for chave in sorted(set(registro) - soltas)
        ]
        assert not curadas, (
            f"há {len(curadas)} lápide(s) declarando símbolo como sem caminho "
            "enquanto ALGO em produção já o alcança:\n"
            + "\n".join(f"  - {c}" for c in curadas)
            + "\nAPAGUE a entrada. A cura chegou e a lápide ficou — é assim "
            "que um registro honesto vira mentira, e a próxima pessoa perde "
            "uma tarde descobrindo que o texto está velho."
        )

    def test_nenhum_simbolo_esta_nos_dois_registros(self) -> None:
        """Ou não é promessa, ou é dívida. Estar nos dois é não ter decidido."""
        ambos = sorted(set(_NAO_E_PROMESSA) & set(_SEM_CAMINHO_HOJE))
        assert not ambos, (
            f"estes símbolos estão declarados como 'não é promessa' E como "
            f"dívida: {ambos}\nESCOLHA um."
        )

    def test_as_razoes_dos_simbolos_nao_envelhecem_caladas(self) -> None:
        """Sem isto, os registros viram o lugar onde se esconde o que incomoda."""
        _confere_razoes(*_registros_de_promessa())

    def test_todo_ponto_de_entrada_tem_fonte_viva(self) -> None:
        """A lista de entradas é o chão da régua — e chão apodrece calado."""
        for entrada, (fonte, agulha, razao) in _PONTOS_DE_ENTRADA.items():
            alvo = _SRC / entrada
            assert alvo.is_file(), (
                f"o ponto de entrada {entrada!r} não existe mais em `src/`.\n"
                f"Declarado por: {razao}\n"
                "APAGUE a entrada se a boca morreu, ou corrija o caminho."
            )
            arquivo = _RAIZ / fonte
            assert arquivo.is_file(), (
                f"a FONTE de {entrada!r} sumiu: {fonte}\nDeclarado por: {razao}"
            )
            assert agulha in arquivo.read_text(encoding="utf-8", errors="ignore"), (
                f"a fonte {fonte} não diz mais o que declara {entrada!r} como "
                f"ponto de entrada — a agulha {agulha!r} não está lá.\n"
                f"Declarado por: {razao}\n"
                "CONFIRA se a boca mudou de forma (e corrija a agulha) ou se "
                "a boca morreu (e então o módulo virou dívida, não entrada)."
            )


_INSTRUMENTOS_DO_ENSAIO = ("olhar", "ver")


class TestAPonteDaInterfaceNovaEProducao:
    """A janela que o piloto abre conta como caminho — a régua que a mede, não."""

    def test_a_cadeia_do_lancador_da_interface_nova_esta_viva(self) -> None:
        """Os TRÊS elos, conferidos contra o que cada arquivo diz hoje."""
        piloto = _RAIZ / _PILOTO_DA_INTERFACE_NOVA
        assert piloto.is_file(), (
            f"a boca declarada da interface nova não existe: {piloto}\n"
            "CORRIJA `_PILOTO_DA_INTERFACE_NOVA`, ou APAGUE a declaração se a "
            "interface passou a entrar por outro lugar — e então tudo o que só "
            "o piloto alcançava volta a ser dívida, que é a verdade."
        )
        quebrados = []
        for fonte, agulha, razao in _CADEIA_DA_INTERFACE_NOVA:
            arquivo = _RAIZ / fonte
            if not arquivo.is_file():
                quebrados.append(f"a fonte {fonte!r} sumiu — {razao}")
                continue
            if agulha not in arquivo.read_text(encoding="utf-8", errors="ignore"):
                quebrados.append(
                    f"{fonte!r} não diz mais {agulha!r} — {razao}"
                )
        assert not quebrados, (
            f"a cadeia que faz o piloto ser produção quebrou em "
            f"{len(quebrados)} de {len(_CADEIA_DA_INTERFACE_NOVA)} elo(s):\n"
            + "\n".join(f"  - {q}" for q in quebrados)
            + "\nCONFIRA se o elo mudou de forma (e corrija a agulha) ou se a "
            "interface deixou de ser aberta assim (e então a ponte não é mais "
            "produção, e as curas que só a ponte alcança voltam a ser dívida)."
        )

    def test_a_ponte_e_o_fecho_da_boca_e_nao_a_pasta_inteira(self) -> None:
        """A ponte é o que o piloto IMPORTA — não o que mora ao lado dele."""
        ponte = pontes_vivas()
        assert Path(_PILOTO_DA_INTERFACE_NOVA).stem in ponte, (
            "o fecho não contém nem a própria boca — `pontes_vivas` quebrou, e "
            "com o fecho a interface nova inteira sumiu da produção"
        )
        assert "mesa_viva" in ponte, (
            "o fecho não alcança `mesa_viva`, que o piloto importa e que é o "
            "dono da mesa para a Controles e para a fita — o seguimento de "
            "`import irmão` parou de funcionar"
        )
        pasta = _RAIZ / _PASTA_DA_PONTE
        assert len(ponte) < len(list(pasta.glob("*.py"))), (
            "o fecho engoliu a pasta inteira — ele deixou de ser um fecho e "
            "virou um `glob`, e o instrumento de ensaio entrou junto com a ponte"
        )

    def test_o_instrumento_de_ensaio_nao_entra_no_fecho(self) -> None:
        """O que MEDE a tela não é a tela — e as duas moram na mesma pasta."""
        pasta = _RAIZ / _PASTA_DA_PONTE
        sumidos = [
            nome for nome in _INSTRUMENTOS_DO_ENSAIO
            if not (pasta / f"{nome}.py").is_file()
        ]
        assert not sumidos, (
            f"estes instrumentos não existem mais em {_PASTA_DA_PONTE}: "
            f"{sumidos}\nATUALIZE `_INSTRUMENTOS_DO_ENSAIO` — uma testemunha "
            "que sumiu deixa este caso verde sem medir nada."
        )
        ponte = pontes_vivas()
        invasores = sorted(set(_INSTRUMENTOS_DO_ENSAIO) & set(ponte))
        assert not invasores, (
            f"instrumento de ensaio entrou no fecho da ponte: {invasores}\n"
            "Ou o piloto passou a importar a própria régua (e aí é o piloto "
            "que está errado), ou `pontes_vivas` virou varredura de pasta. "
            "Enquanto isso valer, uma cura chamada só pela régua conta como "
            "ligada — que é a dívida que este portão existe para acusar."
        )

    def test_o_ensaio_de_dentro_do_piloto_e_reconhecida(self) -> None:
        """As flags do piloto são colhidas, e o ``if not`` NÃO é podado."""
        piloto = _arvore(_RAIZ / _PILOTO_DA_INTERFACE_NOVA)
        flags = _flags_de_ensaio(piloto)
        assert {"prova_no_aparelho", "prova_clique", "oculta"} <= flags, (
            f"as mordidas do piloto não foram colhidas dos `add_argument`: "
            f"{sorted(flags)}\n`_flags_de_ensaio` parou de ver o idioma, e "
            "com isso toda a poda virou decoração."
        )
        positivo = ast.parse("if self.args.prova_no_aparelho:\n    x()\n").body[0]
        negativo = ast.parse("if not args.sem_cor:\n    x()\n").body[0]
        assert isinstance(positivo, ast.If) and isinstance(negativo, ast.If)
        assert _lado_de_ensaio(positivo, flags) == "body", (
            "a guarda POSITIVA de uma mordida deixou de marcar o corpo como "
            "ensaio — `--prova-gesto` voltou a contar como caminho"
        )
        assert _lado_de_ensaio(negativo, flags) == "orelse", (
            "a guarda NEGADA foi lida como ensaio: a poda vai cortar o corpo "
            "que roda SEM a flag, que é justamente a espinha viva"
        )

    def test_nenhuma_promessa_e_alcancada_so_pelo_ensaio(self) -> None:
        """A distância entre as duas réguas — e hoje é ZERO."""
        podada = set(promessas_sem_caminho())
        inteira = set(promessas_sem_caminho(podar_o_ensaio=False))
        so_o_ensaio = sorted(podada - inteira)
        assert not so_o_ensaio, (
            "estas promessas só são alcançadas por um pedaço de MORDIDA do "
            "piloto — `--prova-gesto`, `--sem-ponte`, `--arranca-enderecos` — e "
            "por mais nada:\n"
            + "\n".join(f"  - {c}" for c in so_o_ensaio)
            + "\nA régua não é caminho. FIE a cura na espinha viva do piloto "
            "(o tique, a pintura, o gesto de quem usa), ou declare-a como dívida. "
            "Uma cura que só a própria prova exercita é uma cura desligada com "
            "teste verde."
        )


def _copia_de_src(destino: Path, *, sem_a_ponte: bool = False) -> Path:
    """Uma cópia de ``src/`` onde se pode fabricar defeito sem sujar a árvore.

    ``sem_a_ponte`` tira só a BOCA (o piloto): o motor da janela mora ao lado em
    ``interface/`` desde 02/10/2026, e podar a pasta inteira levaria a
    ``JanelaDaAba`` junto, que é o que a mordida da boca precisa ver acusada.
    """
    copia = destino / "src" / "hefesto_dualsense4unix"
    copia.parent.mkdir(parents=True, exist_ok=True)
    padroes = ["__pycache__", "*.pyc"]
    if sem_a_ponte:
        padroes.append(Path(_PILOTO_DA_INTERFACE_NOVA).name)
    shutil.copytree(_SRC, copia, ignore=shutil.ignore_patterns(*padroes))
    for roteiro in (*_ROTEIROS_DE_PRODUCAO, *_LANCADORES):
        origem = _RAIZ / roteiro
        if origem.is_file():
            (destino / roteiro).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(origem, destino / roteiro)
    return copia


class TestOPortaoMorde:
    """Um portão que nunca reprovou é uma decoração com nome de portão."""

    def test_o_python_de_uma_linha_do_install_conta_como_chamador(self) -> None:
        embutido = "\n".join(trechos_python_embutidos(_RAIZ / "install.sh"))
        assert "sys.exit(escolher_a_tela())" in embutido

    def test_a_varredura_enxerga_os_chamadores_que_existem(self) -> None:
        """A régua conferida contra contagem independente."""
        soltas = promessas_sem_caminho()
        assert len(soltas) < 150, (
            f"a varredura acusou {len(soltas)} promessas soltas — a régua "
            "quebrou. MEDIDO em 22/08/2026: 60 com a régua de alcance (eram 33 "
            "com a régua plana), e a regra ingênua ('chamador fora do próprio "
            "arquivo') dava 846.\n"
            "TETO DE 150, REMEDIDO em 07/09/2026, e o que autoriza subir NÃO é "
            "o número — é a razão dele: 135 soltas, 134 DECLARADAS, e ZERO "
            "lápide declarada que já tem caminho. Registro e varredura andam "
            "juntos, casa a casa, que é a única forma de um teto que sobe não "
            "ser um teto que desistiu.\n"
            "DE ONDE VEIO O CRESCIMENTO: a janela GTK saiu inteira em 06/09 "
            "(`D-0609-GTK-LEVA-INTEIRA`) e levou os CHAMADORES junto. Símbolo "
            "que era chamado de dentro da janela virou solto sem ninguém escrever "
            "uma linha — o produto encolheu, a lista cresceu, e as duas coisas "
            "são a MESMA.\n"
            "A REGRA CONTINUA: se este número subir sem `_SEM_CAMINHO_HOJE` "
            "crescer junto, É a régua quebrando, não a casa."
        )
        alcancados = modulos_alcancados()
        assert len(alcancados) > 150, (
            f"o fecho de import alcançou só {len(alcancados)} módulos — algum "
            "ponto de entrada de `_PONTOS_DE_ENTRADA` deixou de existir, ou a "
            "resolução de import quebrou. Em 22/08/2026 eram 196 de 201."
        )
        assert (
            "daemon/subsystems/gamepad.py::sync_steam_input_exception"
            not in soltas
        ), (
            "a varredura não vê chamada direta "
            "(`sync_steam_input_exception` em "
            "`src/hefesto_dualsense4unix/daemon/subsystems/gamepad.py:1209`) — e é a chamada que "
            "prova que a exceção do Steam Input continua viva"
        )
        assert (
            "integrations/proton_pin.py::lock_proton_for_all_games" not in soltas
        ), (
            "a varredura não vê despacho por STRING — `getattr(pin, "
            '"lock_proton_for_all_games", None)` em '
            "`src/hefesto_dualsense4unix/interface/pacotes/a09_sistema.py:2698` "
            "(`lock_proton_for_all_games`) é o ÚNICO caminho "
            "deste "
            "símbolo. Foi assim que a passada anterior errou cinco vezes numa "
            "só medição."
        )
        assert not any(chave.startswith("cli/cmd_") for chave in soltas), (
            "algum subcomando de CLI foi acusado: a isenção por decorador "
            "(@app.command) parou de funcionar e o portão vai gritar 41 vezes"
        )
        assert not any(chave.startswith("plugin_api/") for chave in soltas), (
            "o contrato de plugin foi acusado — os hooks `on_*` são chamados "
            "por terceiros e não podem ser cobrados por chamador em `src/`"
        )

    def test_a_varredura_enxerga_a_unica_env_escrita_de_verdade(self) -> None:
        """O detector de ESCRITA de ambiente, contra contagem independente."""
        assert portas_que_ligam("HEFESTO_BROKER_NO_NASCE_FECHADO") == ["unit"], (
            "o detector não vê `Environment=HEFESTO_BROKER_NO_NASCE_FECHADO=` em "
            "`assets/systemd/hefesto-hidraw-broker.service:44` (`__NO_NASCE_FECHADO__`) — a régua "
            "de "
            "escrita de ambiente quebrou"
        )

    def test_o_detector_de_ambiente_nao_confunde_citacao_com_escrita(self) -> None:
        """Citar não é ligar, e é essa diferença que o portão inteiro mede."""
        assert not portas_que_ligam(
            "HEFESTO_DUALSENSE4UNIX_DUALSENSE_MIC_INTENDED"
        ), (
            "o detector aceitou o COMENTÁRIO de "
            "`install.sh:302-302` (`WITH_WIREPLUMBER_FIX`) como escrita"
        )
        assert not portas_que_ligam("HEFESTO_DUALSENSE4UNIX_IPC_SOCKET_NAME"), (
            "o detector aceitou a LEITURA do socket como escrita"
        )

    def test_uma_promessa_fabricada_e_acusada_sem_estar_na_lista(
        self, tmp_path: Path
    ) -> None:
        """A prova que vale: o portão pega a PRÓXIMA, não as já escritas."""
        copia = _copia_de_src(tmp_path)
        (copia / "daemon" / "cura_recem_nascida.py").write_text(
            '"""Uma cura escrita e nunca ligada — o defeito-mãe, fabricado."""\n'
            "\n\n"
            "def rearmar_o_gatilho_da_cor() -> bool:\n"
            '    """Faz algo importante que nada no produto pede."""\n'
            "    return True\n"
            "\n\n"
            "class RegistroDeCoresPorAparelho:\n"
            '    """Uma classe que ninguém instancia."""\n'
            "\n"
            "    def aplicar(self) -> None:\n"
            "        return None\n",
            encoding="utf-8",
        )

        soltas = set(promessas_sem_caminho(copia))
        fabricadas = {
            "daemon/cura_recem_nascida.py::rearmar_o_gatilho_da_cor",
            "daemon/cura_recem_nascida.py::RegistroDeCoresPorAparelho",
        }
        assert fabricadas <= soltas, (
            "o portão NÃO acusou a promessa fabricada — ele não pega a "
            f"próxima, só cataloga as de hoje. Acusadas: "
            f"{sorted(soltas & fabricadas)}"
        )
        declaradas = set(_NAO_E_PROMESSA) | set(_SEM_CAMINHO_HOJE)
        assert not (fabricadas & declaradas), (
            "a promessa fabricada está nos registros de classificação — a "
            "mordida está medindo a lista, não o portão"
        )
        assert not (fabricadas & set(promessas_sem_caminho())), (
            "a árvore de verdade foi contaminada pela mordida"
        )

    def test_fiar_a_promessa_fabricada_a_faz_sumir_da_acusacao(
        self, tmp_path: Path
    ) -> None:
        """A outra metade: o portão CALA quando a cura é entregue."""
        copia = _copia_de_src(tmp_path)
        (copia / "daemon" / "cura_recem_nascida.py").write_text(
            "def rearmar_o_gatilho_da_cor() -> bool:\n    return True\n",
            encoding="utf-8",
        )
        chave = "daemon/cura_recem_nascida.py::rearmar_o_gatilho_da_cor"
        assert chave in promessas_sem_caminho(copia)

        (copia / "daemon" / "chamador_da_cura.py").write_text(
            "from hefesto_dualsense4unix.daemon.cura_recem_nascida import (\n"
            "    rearmar_o_gatilho_da_cor,\n"
            ")\n"
            "\n\n"
            "def borda_do_produto() -> bool:\n"
            "    return rearmar_o_gatilho_da_cor()\n",
            encoding="utf-8",
        )
        assert chave in promessas_sem_caminho(copia), (
            "a cura sumiu da acusação com um chamador que NINGUÉM alcança — o "
            "fecho de import parou de valer e a corrente fechada em si mesma "
            "voltou a passar"
        )

        entrada = copia / "cli" / "app.py"
        entrada.write_text(
            "from hefesto_dualsense4unix.daemon.chamador_da_cura import (\n"
            "    borda_do_produto,\n"
            ")\n\n"
            + entrada.read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        assert chave not in promessas_sem_caminho(copia), (
            "o portão continuou acusando uma promessa JÁ FIADA — ele grita "
            "sempre, e um portão que grita sempre é desligado na primeira "
            "semana"
        )

    def test_um_chamador_so_em_tests_nao_conta_como_caminho(
        self, tmp_path: Path
    ) -> None:
        """A linha que separa a dívida solta do resto da árvore."""
        copia = _copia_de_src(tmp_path)
        (copia / "daemon" / "cura_recem_nascida.py").write_text(
            "def rearmar_o_gatilho_da_cor() -> bool:\n    return True\n",
            encoding="utf-8",
        )
        testes = tmp_path / "tests" / "unit"
        testes.mkdir(parents=True)
        (testes / "test_cura_recem_nascida.py").write_text(
            "from hefesto_dualsense4unix.daemon.cura_recem_nascida import (\n"
            "    rearmar_o_gatilho_da_cor,\n"
            ")\n"
            "\n\n"
            "def test_a_cura_devolve_true() -> None:\n"
            "    assert rearmar_o_gatilho_da_cor() is True\n",
            encoding="utf-8",
        )
        assert (
            "daemon/cura_recem_nascida.py::rearmar_o_gatilho_da_cor"
            in promessas_sem_caminho(copia)
        ), (
            "o portão aceitou um chamador de `tests/` como caminho de produção "
            "— é exatamente esse engano que fez 52 das 60 curas desta lista "
            "parecerem entregues por meses"
        )

    def test_arrancar_o_unico_chamador_de_uma_cura_viva_a_acusa(
        self, tmp_path: Path
    ) -> None:
        """A mordida sobre o produto de verdade, e não sobre um exemplo."""
        copia = _copia_de_src(tmp_path)
        alvo = copia / "daemon" / "subsystems" / "gamepad.py"
        texto = alvo.read_text(encoding="utf-8")
        arrancado, chamadas = re.subn(
            r"^(\s+)sync_steam_input_exception\(", r"\1_chamada_arrancada(", texto, flags=re.M)
        assert chamadas == 1, (
            f"{chamadas} chamada(s) de sync_steam_input_exception no gamepad.py — esta mordida "
            "precisa de outro alvo, senão deixa de morder em silêncio"
        )
        alvo.write_text(arrancado, encoding="utf-8")

        chave = "daemon/subsystems/gamepad.py::sync_steam_input_exception"
        assert chave in promessas_sem_caminho(copia), (
            "arrancado o único chamador, o portão NÃO acusou — ele não morde"
        )
        assert chave not in promessas_sem_caminho(), (
            "a árvore de verdade foi contaminada pela mordida"
        )

    def test_comentar_a_chamada_do_heredoc_devolve_a_acusacao(
        self, tmp_path: Path
    ) -> None:
        """A mordida do heredoc, sobre a árvore de verdade.

        O alvo é o `forbidden_reintroductions`, que só o heredoc do `install.sh` chama. Era o
        `strip_quirks_token` do `uninstall.sh` até 21/10/2026, quando o 86aff7e28 deu a ele um
        chamador no próprio módulo e a mordida deixou de morder.
        """
        copia = _copia_de_src(tmp_path)
        chave = "integrations/kernel_cmdline.py::forbidden_reintroductions"
        assert chave not in promessas_sem_caminho(copia), (
            "com o `install.sh` inteiro o portão AINDA acusa "
            f"{chave!r} — a varredura continua cega ao Python embutido em "
            "heredoc, e a lista de dívida segue cobrando de quem está certo"
        )

        roteiro = tmp_path / "install.sh"
        texto = roteiro.read_text(encoding="utf-8")
        chamada = "violations = kc.forbidden_reintroductions(actions)"
        assert chamada in texto, (
            "a chamada mudou de forma no `install.sh` — esta mordida precisa "
            "de outro alvo, senão deixa de morder em silêncio"
        )
        roteiro.write_text(
            texto.replace(chamada, "violations = []"), encoding="utf-8"
        )

        assert chave in promessas_sem_caminho(copia), (
            "arrancada a chamada do heredoc, o portão NÃO voltou a acusar "
            f"{chave!r}. Ou ele está lendo o roteiro como texto solto, ou ele "
            "parou de olhar o roteiro da CÓPIA e está medindo a árvore viva"
        )
        assert chave not in promessas_sem_caminho(), (
            "a árvore de verdade foi contaminada pela mordida"
        )

    def test_o_ponto_de_entrada_declarado_e_o_que_abre_o_alcance(
        self, tmp_path: Path
    ) -> None:
        """A mordida de ``_PONTOS_DE_ENTRADA``, sobre a árvore de verdade."""
        copia = _copia_de_src(tmp_path)
        chave = "integrations/steam_input_ponte.py::garantir_ponte"
        assert chave not in promessas_sem_caminho(copia), (
            f"com a lista inteira o portão AINDA acusa {chave!r} — o ponto de "
            "entrada declarado não abre alcance nenhum, e um módulo que a unit "
            "do guarda roda a cada saída da Steam vira dívida"
        )

        (copia / "integrations" / "steam_input_ponte.py").unlink()

        soltas = promessas_sem_caminho(copia)
        assert "integrations/apelido_do_dongle.py::costurar_a_mesa" in soltas, (
            "sem o ponto de entrada a varredura devolveu algo inesperado — a "
            "medição de controle caiu junto e este caso não prova nada"
        )
        assert chave not in _promessas_publicas_por_chave(copia), (
            "o arquivo foi apagado da cópia e o símbolo continua sendo listado "
            "como promessa pública — a mordida está medindo a árvore viva"
        )
        assert chave not in promessas_sem_caminho(), (
            "a árvore de verdade foi contaminada pela mordida"
        )

    def test_sem_a_boca_da_interface_nova_a_janela_do_webview_e_divida(
        self, tmp_path: Path
    ) -> None:
        """A mordida da BOCA da interface nova, nas duas pontas."""
        chave = "interface/janela.py::JanelaDaAba"
        assert chave not in promessas_sem_caminho(), (
            f"{chave!r} está acusada na árvore viva — a boca da interface nova "
            "parou de abrir alcance, e o portão voltou a chamar de dívida a "
            "janela que a usuária tem aberta"
        )
        copia = _copia_de_src(tmp_path, sem_a_ponte=True)
        assert not pontes_vivas(tmp_path), (
            "a cópia nasceu com ponte mesmo pedida SEM a ponte — o `sem_a_ponte` "
            "parou de podar `interface/`, e esta mordida deixou de medir a "
            "declaração"
        )
        assert chave in promessas_sem_caminho(copia), (
            "sem o piloto, o portão NÃO voltou a acusar a janela do WebView: a "
            "absolvição da janela vem de outro lugar, e a cadeia declarada em "
            "`_CADEIA_DA_INTERFACE_NOVA` não está segurando nada"
        )

    def test_a_cura_chamada_so_pela_mordida_do_piloto_continua_acusada(
        self, tmp_path: Path
    ) -> None:
        """O ponto delicado da migração, medido em vez de afirmado."""
        copia = _copia_de_src(tmp_path, sem_a_ponte=True)
        (copia / "daemon" / "cura_recem_nascida.py").write_text(
            "def rearmar_o_gatilho_da_cor() -> bool:\n    return True\n",
            encoding="utf-8",
        )
        chave = "daemon/cura_recem_nascida.py::rearmar_o_gatilho_da_cor"

        pasta = tmp_path / _PASTA_DA_PONTE
        pasta.mkdir(parents=True, exist_ok=True)
        piloto = tmp_path / _PILOTO_DA_INTERFACE_NOVA
        cabeca = (
            "import argparse\n"
            "\n"
            "from hefesto_dualsense4unix.daemon import cura_recem_nascida\n"
            "\n\n"
            "class Janela:\n"
            "    def __init__(self, args):\n"
            "        self.args = args\n"
            "\n"
            "    def _instalar(self):\n"
        )
        rabo = (
            "\n"
            "    def _marcar_gestos_de_mentira(self):\n"
            "        return cura_recem_nascida.rearmar_o_gatilho_da_cor()\n"
            "\n\n"
            "def main():\n"
            "    p = argparse.ArgumentParser()\n"
            '    p.add_argument("--prova-gesto", action="store_true")\n'
            "    return Janela(p.parse_args())\n"
        )
        piloto.write_text(
            cabeca
            + "        if self.args.prova_gesto:\n"
            + "            self._marcar_gestos_de_mentira()\n"
            + rabo,
            encoding="utf-8",
        )
        assert pontes_vivas(tmp_path), (
            "o piloto fabricado não virou ponte — o fecho não achou a boca, e "
            "as duas medições abaixo passariam por ausência"
        )
        assert chave in promessas_sem_caminho(copia), (
            "a cura chamada SÓ de dentro de `if self.args.prova_gesto:` foi "
            "dada por ligada. A poda do ensaio parou de valer, e a partir "
            "daqui basta uma linha na régua para uma cura desligada ficar "
            "verde — que é exatamente a dívida que este portão existe para ver."
        )
        assert chave not in promessas_sem_caminho(copia, podar_o_ensaio=False), (
            "com a ponte INTEIRA a cura continuou acusada — então não é a poda "
            "que a está acusando, e esta mordida não mede a distinção entre "
            "espinha e ensaio"
        )

        piloto.write_text(
            cabeca
            + "        self._marcar_gestos_de_mentira()\n"
            + rabo,
            encoding="utf-8",
        )
        assert chave not in promessas_sem_caminho(copia), (
            "tirada a guarda, a chamada passou a ser espinha viva e o portão "
            "continuou acusando — a poda ficou larga demais e agora cobra de "
            "quem está fiado, que é o defeito mais caro que este portão pode ter"
        )
        assert chave not in promessas_sem_caminho(), (
            "a árvore de verdade foi contaminada pela mordida"
        )

    def test_a_corrente_fechada_em_si_mesma_nao_passa_mais(
        self, tmp_path: Path
    ) -> None:
        """DEFEITO (a): ``A`` chama ``B``, ``B`` chama ``A``, e mais ninguém."""
        copia = _copia_de_src(tmp_path)
        (copia / "daemon" / "corrente_fechada.py").write_text(
            "def entrar_no_ciclo() -> int:\n"
            "    return sair_do_ciclo() + 1\n"
            "\n\n"
            "def sair_do_ciclo() -> int:\n"
            "    if False:\n"
            "        return entrar_no_ciclo()\n"
            "    return 0\n",
            encoding="utf-8",
        )
        chaves = {
            "daemon/corrente_fechada.py::entrar_no_ciclo",
            "daemon/corrente_fechada.py::sair_do_ciclo",
        }

        plana = _regua_plana(copia)
        assert not (chaves & plana), (
            "a régua PLANA acusou a corrente fechada — então não é a régua "
            "de ontem, e esta mordida não está medindo a troca de 22/08/2026"
        )
        assert chaves <= set(promessas_sem_caminho(copia)), (
            "a régua de ALCANCE deixou passar a corrente fechada em si mesma: "
            "dois símbolos que ninguém alcança se satisfazendo um ao outro. É "
            "exatamente o defeito que a troca de 22/08/2026 existe para fechar"
        )
        assert not (chaves & set(promessas_sem_caminho())), (
            "a árvore de verdade foi contaminada pela mordida"
        )

    def test_a_colisao_de_nome_entre_modulos_nao_perdoa_mais(
        self, tmp_path: Path
    ) -> None:
        """DEFEITO (b): um nome não é um endereço."""
        copia = _copia_de_src(tmp_path)
        (copia / "daemon" / "orfa_com_nome_comum.py").write_text(
            "class LevantamentoDaMesa:\n"
            '    """A órfã de verdade — ninguém a instancia."""\n'
            "\n"
            "    def valor(self) -> int:\n"
            "        return 0\n",
            encoding="utf-8",
        )
        (copia / "cli" / "homonimo_alcancado.py").write_text(
            "class LevantamentoDaMesa:\n"
            "    def valor(self) -> int:\n"
            "        return 1\n"
            "\n\n"
            "def usar() -> int:\n"
            "    return LevantamentoDaMesa().valor()\n",
            encoding="utf-8",
        )
        alvo = copia / "cli" / "app.py"
        alvo.write_text(
            "from hefesto_dualsense4unix.cli.homonimo_alcancado import usar\n\n"
            + alvo.read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        chave = "daemon/orfa_com_nome_comum.py::LevantamentoDaMesa"

        assert chave not in _regua_plana(copia), (
            "a régua PLANA acusou a órfã mesmo com o homônimo presente — então "
            "não é a régua de ontem, e esta mordida não mede a troca"
        )
        assert chave in promessas_sem_caminho(copia), (
            "a régua de ALCANCE perdoou a órfã por causa de um homônimo em "
            "outro módulo — o nome voltou a valer como endereço, e a colisão "
            "de nome (defeito b de 22/08/2026) está de volta"
        )
        assert (
            "cli/homonimo_alcancado.py::LevantamentoDaMesa"
            not in promessas_sem_caminho(copia)
        ), (
            "o homônimo ALCANÇADO foi acusado junto — a resolução por módulo "
            "ficou estrita demais e passou a cobrar de quem está fiado"
        )
        assert chave not in promessas_sem_caminho(), (
            "a árvore de verdade foi contaminada pela mordida"
        )

    def test_o_comentario_do_roteiro_nao_conta_como_chamada(self) -> None:
        """Citar não é chamar — a mesma linha que separa o P3a inteiro."""
        embutido = "\n".join(trechos_python_embutidos(_RAIZ / "uninstall.sh"))
        assert "kc.plano_de_devolucao(tokens" in embutido, (
            "o extrator não achou a chamada dentro do heredoc de "
            "`uninstall.sh:1573` (`_cmdline_plan`) — o delimitador ou a linha de abertura mudaram"
        )
        assert "CMDLINE_OWNERS_FILE=" not in embutido, (
            "o extrator engoliu o shell de "
            "`uninstall.sh:1557-1557` (`CMDLINE_OWNERS_FILE`) junto com o "
            "heredoc — ele está pegando texto demais, e menção viraria prova"
        )

    def test_uma_chave_de_ambiente_inventada_aparece_sem_mao(self) -> None:
        """Se ``portas_que_ligam`` devolvesse algo para qualquer coisa, a"""
        assert not portas_que_ligam("HEFESTO_DUALSENSE4UNIX_CHAVE_QUE_NAO_EXISTE")

    def test_o_que_o_build_deixou_nao_e_porta(self, tmp_path: Path) -> None:
        """Um `.rlib` não liga interruptor nenhum — e reprova nos dois sentidos."""
        env = "HEFESTO_DUALSENSE4UNIX_CHAVE_QUE_NAO_EXISTE"
        applet = tmp_path / "packaging" / "um-pacote-em-rust"
        artefato = applet / "target" / "debug"
        artefato.mkdir(parents=True)
        (artefato / "libhefesto_applet.rlib").write_text(
            f"\x7fELF\x00\x00\n{env}=1\n\x00", encoding="utf-8"
        )
        assert not portas_que_ligam(env, tmp_path), (
            "um artefato sob `target/` foi aceito como porta — o portão passou "
            "a acreditar no que o compilador deixou, e a dívida some sozinha"
        )

        (applet / "hefesto-applet.service").write_text(
            f"[Service]\nEnvironment={env}=1\n", encoding="utf-8"
        )
        assert portas_que_ligam(env, tmp_path) == ["empacotamento"], (
            "a poda cegou o detector para uma porta de VERDADE em "
            "`packaging/` — a exclusão levou junto o que devia preservar"
        )

    def test_o_environment_que_o_sed_acrescenta_a_unit_e_porta(self, tmp_path: Path) -> None:
        """O `sed …/a Environment=` do empacotamento liga a chave; o `grep` que confere, não."""
        env = "HEFESTO_DUALSENSE4UNIX_CHAVE_QUE_NAO_EXISTE"
        nix = tmp_path / "packaging" / "nix"
        nix.mkdir(parents=True)
        (nix / "confere.nix").write_text(
            f'grep -q "^Environment={env}=" $out/unit.service\n', encoding="utf-8"
        )
        assert not portas_que_ligam(env, tmp_path), (
            "o detector aceitou o `grep` que CONFERE a linha como escrita"
        )
        (nix / "package.nix").write_text(
            f'sed -i "/^ExecStart=/a Environment={env}=/nix/store/x" $out/unit.service\n',
            encoding="utf-8",
        )
        assert portas_que_ligam(env, tmp_path) == ["empacotamento"], (
            "o detector não vê o `Environment=` que o `sed` acrescenta à unit do pacote"
        )
        assert portas_que_ligam("HEFESTO_BROKER_LOGINCTL") == ["empacotamento"], (
            "o detector não vê a linha que o "
            "`packaging/nix/package.nix:286` (`HEFESTO_BROKER_LOGINCTL`) acrescenta à "
            "unit do broker"
        )

    def test_a_unica_porta_real_da_arvore_sobrevive_a_poda(self) -> None:
        """A poda medida contra a árvore viva, e não contra a plausibilidade."""
        assert portas_que_ligam("HEFESTO_BROKER_NO_NASCE_FECHADO") == ["unit"], (
            "a poda de `_PASTAS_DE_ARTEFATO` levou junto a única porta de "
            "verdade da árvore — a exclusão ficou larga demais"
        )

    def test_a_razao_curta_demais_reprova(self) -> None:
        """A guarda das razões, apontada para si mesma."""
        with pytest.raises(AssertionError, match="não diz onde o caminho se perde"):
            _confere_razoes(("_REGISTRO_FABRICADO", {"exemplo": "porque sim"}))

    def test_a_razao_sem_data_reprova(self) -> None:
        """Idem para a data: lacuna sem idade vira paisagem."""
        with pytest.raises(AssertionError, match="não tem data"):
            _confere_razoes(
                (
                    "_REGISTRO_FABRICADO",
                    {
                        "exemplo": (
                            "uma razão suficientemente longa para passar do "
                            "piso de cento e vinte caracteres, com endereço em "
                            "arquivo.py:1 e com o que a fecharia, mas sem "
                            "nenhuma data escrita."
                        )
                    },
                )
            )


_LAPIDE_FABRICADA_A = "fabricado/primeiro.py::cura_alfa_que_nunca_existiu"
_LAPIDE_FABRICADA_B = "fabricado/segundo.py::cura_beta_que_nunca_existiu"

_RAZAO_FABRICADA = (
    "razão fabricada só para esta mordida, longa o bastante para passar do "
    "piso de cento e vinte caracteres, com endereço em fabricado/x.py:1, com "
    "o que a fecharia, e com data 25/08/2026."
)


class TestOPortaoNaoEscondeMetadeDoQueVe:
    """As réguas que varrem DOIS registros nomeiam os dois, não só o primeiro."""

    def test_a_lapide_curada_nomeia_os_dois_registros(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Uma lápide caduca em CADA registro; as duas têm de sair na acusação."""
        monkeypatch.setitem(
            globals(), "_NAO_E_PROMESSA", {_LAPIDE_FABRICADA_A: _RAZAO_FABRICADA}
        )
        monkeypatch.setitem(
            globals(), "_SEM_CAMINHO_HOJE", {_LAPIDE_FABRICADA_B: _RAZAO_FABRICADA}
        )
        monkeypatch.setitem(
            globals(), "promessas_sem_caminho", lambda raiz=None: {}
        )

        with pytest.raises(AssertionError) as erro:
            TestTodaPromessaPublicaTemCaminho().test_nenhuma_lapide_sobreviveu_a_propria_cura()

        _os_dois_registros_saem_na_acusacao(str(erro.value), "lápide curada")

    def test_o_simbolo_fantasma_nomeia_os_dois_registros(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Idem para o cemitério: citar símbolo apagado, nos dois registros."""
        monkeypatch.setitem(
            globals(), "_NAO_E_PROMESSA", {_LAPIDE_FABRICADA_A: _RAZAO_FABRICADA}
        )
        monkeypatch.setitem(
            globals(), "_SEM_CAMINHO_HOJE", {_LAPIDE_FABRICADA_B: _RAZAO_FABRICADA}
        )
        monkeypatch.setitem(
            globals(), "_promessas_publicas_por_chave", lambda raiz=None: set()
        )

        with pytest.raises(AssertionError) as erro:
            TestTodaPromessaPublicaTemCaminho().test_nenhuma_declaracao_cita_simbolo_que_nao_existe()

        _os_dois_registros_saem_na_acusacao(str(erro.value), "símbolo fantasma")

    def test_a_razao_mal_escrita_nomeia_os_dois_registros(self) -> None:
        """E a guarda das razões: uma queixa em cada registro, as duas na conta."""
        with pytest.raises(AssertionError) as erro:
            _confere_razoes(
                ("_REGISTRO_FABRICADO_A", {_LAPIDE_FABRICADA_A: "porque sim"}),
                ("_REGISTRO_FABRICADO_B", {_LAPIDE_FABRICADA_B: "porque sim"}),
            )

        _os_dois_registros_saem_na_acusacao(str(erro.value), "razão mal escrita")

    def test_a_regua_da_acusacao_dupla_sabe_recusar(self) -> None:
        """O dublê que só sabe passar não é dublê."""
        with pytest.raises(AssertionError, match="escondeu"):
            _os_dois_registros_saem_na_acusacao(
                f"_NAO_E_PROMESSA declara: {_LAPIDE_FABRICADA_A}", "fabricado"
            )


def _os_dois_registros_saem_na_acusacao(mensagem: str, regua: str) -> None:
    """As duas lápides fabricadas têm de estar na MESMA mensagem de falha."""
    faltando = [
        alvo
        for alvo in (_LAPIDE_FABRICADA_A, _LAPIDE_FABRICADA_B)
        if alvo not in mensagem
    ]
    assert not faltando, (
        f"a régua da {regua} escondeu {len(faltando)} de 2 achados: "
        f"{faltando}\n"
        "O `assert` voltou para DENTRO do laço que varre os registros: a "
        "primeira falha aborta o laço e o resto nunca é lido. ACUMULE e "
        "falhe uma vez só, nomeando tudo — ver a regra de varredura de "
        "25/08/2026 no topo deste arquivo.\n"
        f"Mensagem que saiu: {mensagem}"
    )




def _o_que_o_visitante_direto_da(
    mapa: _Mapa, modulo: str
) -> list[tuple[set[tuple[str, str]], set[str]]]:
    contexto = _Contexto(
        mapa,
        modulo,
        _tabela_de_nomes(mapa, modulo, mapa.arvores[modulo], imports=mapa.imports[modulo]),
        mapa.define[modulo],
    )
    saida = []
    for no in mapa.arvores[modulo].body:
        visitante = _Referencias(contexto)
        visitante.visit(no)
        saida.append((visitante.resolvidas, visitante.planas))
    return saida


class TestACaminhadaGuardadaDaOMesmoVeredito:
    """A caminhada por conteúdo (`_Cru`) tem de dar, nó a nó, o que o visitante direto dá."""

    def test_cada_no_de_cada_modulo_resolve_igual_ao_visitante_direto(self) -> None:
        mapa = _mapear(_SRC)
        divergentes = []
        for modulo in mapa.arvores:
            contexto = _Contexto(
                mapa,
                modulo,
                _tabela_de_nomes(
                    mapa, modulo, mapa.arvores[modulo], imports=mapa.imports[modulo]
                ),
                mapa.define[modulo],
            )
            direto = _o_que_o_visitante_direto_da(mapa, modulo)
            guardado = [
                _resolver_cru(cru, contexto) for cru in _crus_do_texto(mapa.textos[modulo])
            ]
            if guardado != direto:
                divergentes.append(modulo)
        assert not divergentes, (
            f"a caminhada guardada diverge do visitante direto em {divergentes[:5]}: "
            "a varredura rápida deixou de ser a mesma régua"
        )
        assert len(mapa.arvores) > 150, "a árvore lida é pequena demais para provar algo"

    def test_mordida_um_resolvedor_que_esquece_as_constantes_diverge(self) -> None:
        """Arrancadas as constantes do `_Cru`, as planas somem e a igualdade reprova."""
        mapa = _mapear(_SRC)
        modulo = next(
            m for m in mapa.arvores if any(c.constantes for c in _crus_do_texto(mapa.textos[m]))
        )
        contexto = _Contexto(
            mapa,
            modulo,
            _tabela_de_nomes(mapa, modulo, mapa.arvores[modulo], imports=mapa.imports[modulo]),
            mapa.define[modulo],
        )
        sem_constantes = [
            _resolver_cru(
                _Cru(cru.cargas, cru.cadeias, frozenset(), cru.de_imports), contexto
            )
            for cru in _crus_do_texto(mapa.textos[modulo])
        ]
        assert sem_constantes != _o_que_o_visitante_direto_da(mapa, modulo)

    def test_cada_fonte_externa_resolve_igual_ao_visitante_direto(self) -> None:
        mapa = _mapear(_SRC)
        externas = _fontes_externas(_RAIZ)
        assert len(externas) > 3, "sem fonte externa não há o que provar"
        divergentes = []
        for rotulo, arvore in externas:
            contexto = _Contexto(
                mapa, rotulo, _tabela_de_nomes(mapa, rotulo, arvore, externo=True), frozenset()
            )
            visitante = _Referencias(contexto)
            visitante.visit(arvore)
            if _resolver_cru(_guardado_da_externa(arvore)[0], contexto) != (
                visitante.resolvidas,
                visitante.planas,
            ):
                divergentes.append(rotulo)
        assert not divergentes, f"a caminhada guardada da fonte externa diverge em {divergentes}"
