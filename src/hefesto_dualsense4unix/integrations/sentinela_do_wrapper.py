"""Sentinela do wrapper de launch: o produto percebe quando a Steam o apaga.

SENTINELA-WRAPPER-01 — 16/08/2026, defeito pego AO VIVO.

O QUE ACONTECEU
---------------
Um jogo funcionou no CABO. No Bluetooth, no início
travou alguns inputs e logo em seguida o controle deixou de ser reconhecido
no jogo, enquanto o perfil do jogo seguia ativo no controle, com tudo
funcionando fora do jogo.

O daemon estava SAUDÁVEL o tempo todo — vpad P1 com os quatro nós, grab retido
(`grab=True ok=True state=held`), `launch_env/steam_app_9900040.env`
materializado com o conteúdo certo. Ele fez a parte dele. O arquivo nunca foi
lido, **porque quem o lê é o wrapper, e o wrapper não rodou**.

As Opções de Inicialização do jogo eram::

    VKD3D_CONFIG=no_upload_hvv %command%

e as dos outros SESSENTA jogos do usuário eram a chamada do `hefesto-launch`. A
Steam guarda **UMA linha por jogo**: quando o `VKD3D_CONFIG` foi posto (quase
certo que para curar o crash de 14/08), ele SUBSTITUIU o wrapper. Ninguém
percebeu, porque a Steam não avisa e o campo aceita qualquer texto.

A cadeia do estrago, medida no `/proc` do jogo rodando:

1. o wrapper não rodou ⇒ `PROTON_DISABLE_HIDRAW` no ambiente do jogo: **zero**
   (só o Hefesto escreve essa variável);
2. o `SDL_GAMECONTROLLER_IGNORE_DEVICES` que chegou ao jogo não era o nosso —
   era a lista gigante da própria Steam;
3. e dentro da lista está `0x054c/0x0df2`, o PID do NOSSO vpad, ao lado do
   `0x054c/0x0ce6`, o do físico: o jogo foi instruído a ignorar OS DOIS;
4. resultado: `event21` (o vpad) — ninguém abriu; `event25` (o físico) — a
   Steam abriu. O jogo ficou sem nenhum. No cabo funcionava porque ali ele
   alcança o aparelho por outro caminho.

O modo de falha é o mais confuso que existe: o controle continua vivo, a luz
acesa, o perfil aplicado — e só o JOGO não enxerga. Sem esta sentinela, o
único jeito de descobrir é perder uma noite de jogo.

O QUE ESTE MÓDULO FAZ, em três camadas independentes
----------------------------------------------------
1. **DETECTAR** (`censo_do_wrapper`) — quais jogos da biblioteca têm a chamada
   do wrapper e quais não têm, a qualquer momento. O `localconfig.vdf` é
   legível com a Steam aberta; só a ESCRITA é que não pode.
2. **AVISAR** (`frase_do_aviso`) — a frase pronta, com o NOME do jogo, para a
   GUI e para o doctor. Diagnóstico que não chega na tela não existe.
   **E EM DUAS FORMAS desde 06/09/2026** (decisão 10-Q5): a inteira, que vai
   ao toast da GTK e ao corpo do cartão da Steam, e a `frase_do_aviso_curta`,
   sem o `AVISO_DA_REGRESSAO`, para a tira de duas linhas da aba Perfis. As duas
   saem de `_frase_do_aviso` — uma redação só, e a diferença numa constante.
3. **REPARAR** (`reparar_ou_adiar`) — repõe o wrapper PRESERVANDO o que já
   estava na linha, ou ADIA dizendo por quê.

A COMPOSIÇÃO QUE PRESERVA A LINHA DO USUÁRIO (medida, não suposta)
-------------------------------------------------------------
O reparo do jogo tem de manter o wrapper **e** o `VKD3D_CONFIG` — soltar
um dos dois troca um defeito por outro. A linha que o `migrate_value` já emite
faz exatamente isso::

    sh -c 'W="$HOME/…/hefesto-launch"; [ -x "$W" ] && exec "$W" "$@";
        exec env "$@"' hefesto-launch VKD3D_CONFIG=no_upload_hvv %command%

e funciona porque o wrapper termina em ``exec env "$@"``: o
`VKD3D_CONFIG=no_upload_hvv` chega como argumento do `env(1)`, que o trata
como assignment. Executado de verdade em 16/08/2026, com wrapper de mentira e
jogo de mentira, o jogo recebeu as três variáveis (`VKD3D_CONFIG`,
`PROTON_DISABLE_HIDRAW`, `SDL_GAMECONTROLLER_IGNORE_DEVICES`) e os argumentos
originais intactos; com o wrapper AUSENTE, recebeu o `VKD3D_CONFIG` e abriu do
mesmo jeito. **Não é preciso — nem se deve — intercalar um `env` extra antes
do `VKD3D_CONFIG`**: a composição de duas camadas já é a certa, e é a mesma
que os outros 60 jogos usam. Inventar uma segunda forma de escrever a linha
quebraria a idempotência (o `atalho_no_lugar` deixaria de casar) —
e com a idempotência, 60 jogos de uma vez.

AS QUATRO PERGUNTAS DO DESENHO, e a resposta de cada uma
--------------------------------------------------------
- **"E se o usuário tirar o wrapper DE PROPÓSITO?"** — Intenção nunca é inferida. A
  única voz que conta é o `jogos_sem_wrapper.txt` (`marcar_jogo_sem_wrapper`,
  um clique na GUI): esses jogos somem do aviso E do reparo, inclusive do
  passo sem flag do install. Uma linha que sumiu sozinha é sempre tratada como
  estrago — a Steam sobrescreve sem avisar, e é o caso comum.
- **"E se a Steam puser LaunchOptions sozinha num jogo novo?"** — O registro
  (`wrapper-visto.json`) guarda os appids que JÁ foram vistos com o wrapper.
  Jogo que nunca esteve lá é ``novo``; jogo que estava e sumiu é
  ``regressao``. Os dois são reparados (é o que o install já faz com todo
  mundo), mas só a regressão ganha a frase *"parou de funcionar"* — que é a
  informação que o usuário não tinha.
- **"O reparo é idempotente?"** — Sim, e não por promessa: ele delega ao
  `apply_wrapper_to_all_games`, cujo gate `atalho_no_lugar` pula quem
  já tem. Rodar dez vezes é igual a rodar uma.
- **"Há backup?"** — Sim, o mesmo do caminho em massa: um
  `.bak.hefesto-launch-<ts>` ao lado de cada vdf tocado, antes de escrever,
  com `tmp` + `replace`. O `localconfig.vdf` guarda a biblioteca inteira do usuário.

A STEAM ABERTA
--------------
A Steam regrava o `localconfig.vdf` ao sair e **engole** qualquer edição feita
por baixo. O reparo por isso detecta e ADIA (`adiado_steam_aberta`), e com um
JOGO aberto adia antes mesmo disso (`adiado_jogo_aberto` — fechar a Steam ali
mataria o jogo). Não há marcador de pendência em disco de propósito: o censo é
uma leitura de arquivo, então basta rodá-lo de novo depois. Estado guardado
sobre um vdf que muda sozinho envelheceria errado — e mentir sobre isso é o
que esta sentinela existe para não fazer.

Módulo 100% stdlib, como os vizinhos `steam_launch_options` e `proton_pin`: o
`doctor.sh` o roda com o `python3` do sistema, sem venv.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import sys
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

try:
    from .steam_launch_options import (
        apply_wrapper_to_all_games,
        atalho_no_lugar,
        atalhos_de_fora_do_arquivo,
        atalhos_do_vdf,
        discover_vdfs,
        garantir_blocos_no_texto,
        has_extended_ignore,
        is_sandboxed_layout,
        juntar_rotulos,
        ler_jogos_sem_wrapper,
        read_apps_by_appid,
        rotulo_do_jogo,
        steam_game_running,
        steam_running,
        tem_o_atalho,
        tirar_o_atalho_dos_jogos,
    )
    from .vigia_do_jogo_novo import ERRO as VIGIA_ERRO
    from .vigia_do_jogo_novo import ESCRITO as VIGIA_ESCRITO
    from .vigia_do_jogo_novo import esperar_a_calma, jogos_novos_a_receber
    from .vigia_do_jogo_novo import garantir as garantir_o_vigia
except ImportError:  # pragma: no cover
    from steam_launch_options import (  # type: ignore[no-redef]
        apply_wrapper_to_all_games,
        atalho_no_lugar,
        atalhos_de_fora_do_arquivo,
        atalhos_do_vdf,
        discover_vdfs,
        garantir_blocos_no_texto,
        has_extended_ignore,
        is_sandboxed_layout,
        juntar_rotulos,
        ler_jogos_sem_wrapper,
        read_apps_by_appid,
        rotulo_do_jogo,
        steam_game_running,
        steam_running,
        tem_o_atalho,
        tirar_o_atalho_dos_jogos,
    )
    from vigia_do_jogo_novo import (  # type: ignore[no-redef]
        ERRO as VIGIA_ERRO,
    )
    from vigia_do_jogo_novo import (  # type: ignore[no-redef]
        ESCRITO as VIGIA_ESCRITO,
    )
    from vigia_do_jogo_novo import (  # type: ignore[no-redef]
        esperar_a_calma,
        jogos_novos_a_receber,
    )
    from vigia_do_jogo_novo import garantir as garantir_o_vigia  # type: ignore[no-redef]

REGISTRO_BASENAME = "wrapper-visto.json"

MOTIVO_REGRESSAO = "regressao"
MOTIVO_NOVO = "novo"
MOTIVO_ESTENDIDO = "ignore_estendido"

REPARO_NADA = "nada_a_fazer"
REPARO_FEITO = "reparado"
REPARO_ADIADO_JOGO = "adiado_jogo_aberto"
REPARO_ADIADO_STEAM = "adiado_steam_aberta"
REPARO_ERRO = "erro"


@dataclass(frozen=True)
class JogoSemWrapper:
    """Um jogo cuja linha de Opções de Inicialização não chama o wrapper."""

    appid: str
    rotulo: str
    opcoes: str | None
    motivo: str
    vdf: str


@dataclass(frozen=True)
class Censo:
    """Fotografia read-only do estado do wrapper na biblioteca inteira."""

    com_wrapper: list[str] = field(default_factory=list)
    faltantes: list[JogoSemWrapper] = field(default_factory=list)
    recusados: list[str] = field(default_factory=list)
    recusados_com_wrapper: list[str] = field(default_factory=list)
    sandbox: list[str] = field(default_factory=list)
    sem_bloco: list[str] = field(default_factory=list)
    erros: list[str] = field(default_factory=list)
    steam_aberta: bool = False
    jogo_aberto: bool = False

    @property
    def regressoes(self) -> list[JogoSemWrapper]:
        """Os que TINHAM o wrapper e perderam — o defeito confuso do jogo."""
        return [j for j in self.faltantes if j.motivo == MOTIVO_REGRESSAO]

    @property
    def novos(self) -> list[JogoSemWrapper]:
        """Os que nunca tiveram — jogo novo, ou biblioteca nunca aplicada."""
        return [j for j in self.faltantes if j.motivo == MOTIVO_NOVO]

    @property
    def intocaveis(self) -> list[JogoSemWrapper]:
        """Linhas que carregam o nosso par numa forma que não sei desmontar."""
        return [j for j in self.faltantes if j.motivo == MOTIVO_ESTENDIDO]

    @property
    def reparaveis(self) -> list[JogoSemWrapper]:
        """O que o `reparar_ou_adiar` de fato consegue consertar sozinho."""
        return [j for j in self.faltantes if j.motivo != MOTIVO_ESTENDIDO]

    def como_dicionario(self) -> dict[str, object]:
        """Forma JSON — é o que o `doctor.sh` consome (`--censo`)."""
        return {
            "com_wrapper": list(self.com_wrapper),
            "faltantes": [
                {
                    "appid": j.appid,
                    "rotulo": j.rotulo,
                    "launch_options": j.opcoes,
                    "motivo": j.motivo,
                    "vdf": j.vdf,
                }
                for j in self.faltantes
            ],
            "recusados": list(self.recusados),
            "recusados_com_wrapper": list(self.recusados_com_wrapper),
            "sandbox": list(self.sandbox),
            "erros": list(self.erros),
            "steam_aberta": self.steam_aberta,
            "jogo_aberto": self.jogo_aberto,
        }


def caminho_do_registro(home: Path | None = None) -> Path:
    """`~/.local/state/hefesto-dualsense4unix/wrapper-visto.json` (XDG)."""
    base = home or Path.home()
    xdg = os.environ.get("XDG_STATE_HOME", "").strip()
    state_home = Path(xdg) if xdg and home is None else base / ".local/state"
    return state_home / "hefesto-dualsense4unix" / REGISTRO_BASENAME


def ler_registro(path: Path | None = None, home: Path | None = None) -> dict[str, str]:
    """AppIDs já vistos com o wrapper → epoch da última vez. Nunca levanta."""
    destino = path if path is not None else caminho_do_registro(home)
    try:
        dados = json.loads(destino.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(dados, dict):
        return {}
    appids = dados.get("appids")
    if not isinstance(appids, dict):
        return {}
    return {
        str(k): str(v)
        for k, v in appids.items()
        if str(k).isdigit()
    }


def gravar_registro(
    appids: Sequence[str], path: Path | None = None, home: Path | None = None
) -> bool:
    """Anota que estes appids foram vistos COM o wrapper. Best-effort."""
    destino = path if path is not None else caminho_do_registro(home)
    atual = ler_registro(destino)
    agora = str(int(time.time()))
    novo = dict(atual)
    for appid in appids:
        alvo = str(appid).strip()
        if alvo.isdigit():
            novo[alvo] = agora
    if novo == atual and destino.exists():
        return True
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        tmp = destino.with_name(destino.name + ".hefesto-tmp")
        tmp.write_text(
            json.dumps({"schema": 1, "appids": novo}, indent=2, sort_keys=True)
            + "\n",
            encoding="utf-8",
        )
        tmp.replace(destino)
        return True
    except OSError:
        return False


def censo_do_wrapper(
    home: Path | None = None,
    vdfs: Sequence[Path] | None = None,
    *,
    registro: Path | None = None,
    recusados: Sequence[str] | None = None,
    anotar: bool = True,
    instalados: Sequence[str] = (),
) -> Censo:
    """Quem tem e quem não tem a chamada do wrapper. **Nunca escreve no vdf.**"""
    fora = list(recusados if recusados is not None else ler_jogos_sem_wrapper())
    fora_set = {str(a).strip() for a in fora}
    com_wrapper: list[str] = []
    recusados_com_wrapper: list[str] = []
    faltantes: list[JogoSemWrapper] = []
    sandbox: list[str] = []
    sem_bloco: list[str] = []
    erros: list[str] = []
    pedidos = [a for a in instalados if a not in fora_set]
    ja_visto = ler_registro(registro, home)

    def contar(appid: str, valor: str | None, onde: Path, nome: str = "") -> None:
        if appid in fora_set:
            if valor is not None and tem_o_atalho(valor):
                recusados_com_wrapper.append(appid)
            return
        if valor is not None and atalho_no_lugar(valor):
            com_wrapper.append(appid)
            return
        if valor is not None and has_extended_ignore(valor):
            motivo = MOTIVO_ESTENDIDO
        elif appid in ja_visto:
            motivo = MOTIVO_REGRESSAO
        else:
            motivo = MOTIVO_NOVO
        rotulo = rotulo_do_jogo(appid, home)
        if nome and rotulo == f"appid {appid}":
            rotulo = f"{nome} (appid {appid})"
        faltantes.append(
            JogoSemWrapper(
                appid=appid, rotulo=rotulo, opcoes=valor, motivo=motivo, vdf=str(onde),
            )
        )

    alvos = list(vdfs) if vdfs is not None else discover_vdfs(home)
    for vdf in alvos:
        if is_sandboxed_layout(vdf):
            sandbox.append(str(vdf))
            continue
        try:
            texto = vdf.read_text(encoding="utf-8")
        except (OSError, ValueError) as exc:
            erros.append(f"{vdf}: {exc}")
            continue
        sem_bloco.extend(
            a for a in garantir_blocos_no_texto(texto, pedidos)[1] if a not in sem_bloco
        )
        apps = read_apps_by_appid(texto)
        if not apps:
            erros.append(
                f"{vdf}: nenhum app no bloco `apps` — leitura provavelmente "
                "pega no meio de uma regravação da Steam; não vou concluir nada"
            )
            continue
        for appid, valor in sorted(apps.items()):
            contar(appid, valor, vdf)

    for vdf in alvos:
        arquivo = atalhos_do_vdf(vdf)
        if arquivo is None or is_sandboxed_layout(vdf):
            continue
        for atalho in atalhos_de_fora_do_arquivo(arquivo):
            contar(atalho.appid, atalho.opcoes, arquivo, nome=atalho.nome)

    if anotar and com_wrapper:
        gravar_registro(com_wrapper, registro, home)

    return Censo(
        com_wrapper=com_wrapper,
        faltantes=faltantes,
        recusados=sorted(fora_set),
        recusados_com_wrapper=sorted(set(recusados_com_wrapper)),
        sandbox=sandbox,
        sem_bloco=sem_bloco,
        erros=erros,
        steam_aberta=steam_running(),
        jogo_aberto=steam_game_running(),
    )


AVISO_DA_REGRESSAO = (
    "Sem essas opções, no Bluetooth o jogo tende a não enxergar controle nenhum — "
    "mesmo com o controle vivo, a luz acesa e o perfil aplicado. "
)


def frase_do_aviso(censo: Censo) -> str:
    """A frase que vai para a TELA (GUI e doctor). `""` = nada a dizer."""
    return _frase_do_aviso(censo, com_o_aviso=True)


def frase_do_aviso_curta(censo: Censo) -> str:
    """A MESMA notícia sem o aviso — decisão 10-Q5, 06/09/2026."""
    if not censo.regressoes:
        return ""
    return _frase_do_aviso(censo, com_o_aviso=False)


def _frase_do_aviso(censo: Censo, *, com_o_aviso: bool) -> str:
    """As duas formas, escritas UMA vez. Ver `frase_do_aviso`."""
    regressoes = censo.regressoes
    novos = censo.novos
    if regressoes:
        nomes = juntar_rotulos([j.rotulo for j in regressoes])
        plural = "jogos perderam" if len(regressoes) > 1 else "jogo perdeu"
        return (
            f"{len(regressoes)} {plural} as Opções de Inicialização do Hefesto "
            f"na Steam: {nomes}. "
            + (AVISO_DA_REGRESSAO if com_o_aviso else "")
            + _como_reparar(censo)
        )
    if novos:
        nomes = juntar_rotulos([j.rotulo for j in novos])
        plural = "jogos nunca receberam" if len(novos) > 1 else "jogo nunca recebeu"
        return (
            f"{len(novos)} {plural} as Opções de Inicialização do Hefesto na "
            f"Steam: {nomes}. " + _como_reparar(censo)
        )
    if censo.intocaveis:
        nomes = juntar_rotulos([j.rotulo for j in censo.intocaveis])
        return (
            f"Opções de Inicialização com a lista de IGNORE estendida à mão em "
            f"{nomes} — não vou tocar nessas opções (remover só o trecho do Hefesto "
            "deixaria um fragmento que impede o jogo de abrir). Reparo manual."
        )
    return ""


def _como_reparar(censo: Censo) -> str:
    """O rodapé da frase: o que fazer AGORA, dado o estado da Steam."""
    if censo.jogo_aberto:
        return (
            "Vou repor assim que o jogo e a Steam fecharem — não mexo agora "
            "porque fechar a Steam com um jogo aberto mata o jogo."
        )
    if censo.steam_aberta:
        return (
            "Preciso da Steam FECHADA para repor (a Steam regrava o arquivo ao "
            "sair e engoliria a correção). Feche a Steam e eu reponho."
        )
    return "Posso repor agora, preservando as opções que você já tinha na linha."


def reparar_ou_adiar(
    home: Path | None = None,
    vdfs: Sequence[Path] | None = None,
    *,
    registro: Path | None = None,
    dry_run: bool = False,
) -> tuple[str, Censo, dict[str, list[dict[str, str]]] | None]:
    """Repõe o wrapper onde ele falta, ou ADIA dizendo por quê.

    Retorna ``(status, censo, resultado_do_apply | None)``. O resultado leva
    também ``removed``: os recusados de quem o atalho saiu.

    A ordem dos portões é a mesma do `main` do `steam_launch_options`, e não é
    negociável: **jogo aberto antes de tudo** (fechar a Steam ali mataria o
    jogo e o progresso não salvo), depois Steam aberta (a edição seria
    engolida na saída da Steam), e só então a escrita.

    O que a escrita preserva, e por quê importa aqui mais que em qualquer
    outro lugar: o jogo precisa do wrapper **e** do `VKD3D_CONFIG` que
    cura o crash de 14/08. Repor o wrapper jogando fora a linha do usuário trocaria
    "o jogo não vê o controle" por "o jogo fecha sozinho", que não é conserto
    nenhum. Quem garante isso é o `migrate_value`, com o atalho no trecho que abre o jogo.

    A LISTA DE IGNORE ESTENDIDA À MÃO ENTRA NO REPARO desde 06/09/2026
    (ONDA5-07-01): o `migrate_value` SUBTRAI o nosso par de dentro da lista
    do usuário, e a atribuição sai inteira e volta inteira — nunca há um instante em
    que a vírgula fique órfã. Fica de fora só o que a subtração não alcança,
    que o censo continua reportando como intocável.
    """
    instalados = jogos_novos_a_receber(home)
    censo = censo_do_wrapper(home, vdfs, registro=registro, instalados=instalados)
    novo_sem_bloco = bool(censo.sem_bloco)
    if not censo.reparaveis and not censo.recusados_com_wrapper and not novo_sem_bloco:
        return REPARO_NADA, censo, None
    if censo.jogo_aberto:
        return REPARO_ADIADO_JOGO, censo, None
    if censo.steam_aberta:
        return REPARO_ADIADO_STEAM, censo, None
    tirado: dict[str, list[dict[str, str]]] = {"removed": [], "errors": []}
    if censo.recusados_com_wrapper:
        tirado = tirar_o_atalho_dos_jogos(
            censo.recusados_com_wrapper,
            home=home,
            vdfs=list(vdfs) if vdfs is not None else None,
            dry_run=dry_run,
        )
    if censo.reparaveis or novo_sem_bloco:
        resultado = apply_wrapper_to_all_games(
            home=home,
            vdfs=list(vdfs) if vdfs is not None else None,
            dry_run=dry_run,
            excluir=censo.recusados,
            instalados=instalados,
        )
    else:
        resultado = {"applied": [], "skipped": [], "errors": []}
    resultado["removed"] = tirado["removed"]
    resultado["errors"] = [*tirado["errors"], *resultado["errors"]]
    if resultado["errors"]:
        return REPARO_ERRO, censo, resultado
    if not dry_run and resultado["applied"]:
        gravar_registro(
            [item["appid"] for item in resultado["applied"]], registro, home
        )
    return REPARO_FEITO, censo, resultado


def _escreve_no_diario() -> bool:
    """A saída é o diário do systemd? O ``JOURNAL_STREAM`` (``dispositivo:inode``) é o do
    ``stdout`` ou do ``stderr`` quando a unidade escreve nele; num terminal, nunca."""
    dito = os.environ.get("JOURNAL_STREAM", "")
    for fd in (1, 2):
        with contextlib.suppress(OSError):
            marca = os.fstat(fd)
            if dito == f"{marca.st_dev}:{marca.st_ino}":
                return True
    return False


def _imprimir_relatorio(censo: Censo, *, so_o_que_mudou: bool = False) -> int:
    """O relatório do censo; ``so_o_que_mudou`` cala a contagem, o que se pulou por escolha e o
    «nada a avisar», e deixa o erro, o jogo sem wrapper e o aviso."""
    if not so_o_que_mudou:
        print(f"[sentinela-wrapper] jogos COM o wrapper: {len(censo.com_wrapper)}")
        for vdf in censo.sandbox:
            print(f"[sentinela-wrapper] vdf sandbox (pulado): {vdf}")
    for erro in censo.erros:
        print(f"[sentinela-wrapper] ERRO: {erro}")
    if censo.recusados and not so_o_que_mudou:
        print(
            "[sentinela-wrapper] fora por escolha do usuário: "
            + ", ".join(censo.recusados)
        )
    for jogo in censo.faltantes:
        print(
            f"[sentinela-wrapper] SEM wrapper ({jogo.motivo}): {jogo.rotulo}"
            + (f"  →  {jogo.opcoes}" if jogo.opcoes else "  →  (sem a linha)")
        )
    aviso = frase_do_aviso(censo)
    if aviso:
        print(f"[sentinela-wrapper] {aviso}")
    elif not so_o_que_mudou:
        print("[sentinela-wrapper] nada a avisar: todo jogo elegível tem o wrapper")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="sentinela_do_wrapper",
        description=(
            "Detecta jogos da Steam que perderam a chamada do wrapper "
            "hefesto-launch, avisa e (com a Steam fechada) repõe preservando "
            "as opções existentes. Sem argumentos, --relatorio."
        ),
    )
    grupo = parser.add_mutually_exclusive_group()
    grupo.add_argument(
        "--relatorio", action="store_true", help="relatório legível (default)"
    )
    grupo.add_argument("--censo", action="store_true", help="o censo em JSON")
    grupo.add_argument(
        "--reparar",
        action="store_true",
        help="repõe o wrapper onde falta (exige Steam fechada; adia se não der)",
    )
    grupo.add_argument(
        "--esperar-a-calma",
        action="store_true",
        help="segura a volta do guarda até a Steam parar de escrever",
    )
    grupo.add_argument(
        "--nao-quero",
        metavar="APPID",
        help="marca um jogo como 'sem wrapper, de propósito'",
    )
    grupo.add_argument(
        "--quero", metavar="APPID", help="desfaz o --nao-quero de um jogo"
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="não escreve nada (com --reparar)"
    )
    parser.add_argument(
        "--so-o-que-mudou",
        action="store_true",
        help=(
            "com --reparar, diz só o que fez, adiou ou falhou; vale sozinho quando a saída é o "
            "diário do systemd (o guarda), e num terminal o relatório sai inteiro"
        ),
    )
    parser.add_argument(
        "--vdf",
        action="append",
        type=Path,
        default=None,
        metavar="ARQUIVO",
        help="localconfig.vdf explícito (repetível; default: descoberta automática)",
    )
    args = parser.parse_args(argv)

    if args.nao_quero or args.quero:
        try:
            from .steam_launch_options import (
                desmarcar_jogo_sem_wrapper,
                marcar_jogo_sem_wrapper,
            )
        except ImportError:  # pragma: no cover
            from steam_launch_options import (  # type: ignore[no-redef]
                desmarcar_jogo_sem_wrapper,
                marcar_jogo_sem_wrapper,
            )
        if args.nao_quero:
            status = marcar_jogo_sem_wrapper(args.nao_quero, nota="pedido na CLI")
        else:
            status = desmarcar_jogo_sem_wrapper(args.quero)
        print(f"[sentinela-wrapper] {status}")
        return 0 if status in ("adicionado", "removido", "ja_estava", "nao_estava") else 1

    if args.censo:
        censo = censo_do_wrapper(vdfs=args.vdf, anotar=False)
        print(json.dumps(censo.como_dicionario(), ensure_ascii=False))
        return 0

    if args.esperar_a_calma:
        esperar_a_calma()
        return 0

    if args.reparar:
        quieto = args.so_o_que_mudou or _escreve_no_diario()
        vigia = garantir_o_vigia(dry_run=args.dry_run)
        if not quieto or vigia in (VIGIA_ESCRITO, VIGIA_ERRO):
            print(f"[sentinela-wrapper] vigia do jogo novo: {vigia}")
        status, censo, _ = reparar_ou_adiar(vdfs=args.vdf, dry_run=args.dry_run)
        _imprimir_relatorio(censo, so_o_que_mudou=quieto)
        if not (quieto and status == REPARO_NADA):
            print(f"[sentinela-wrapper] reparo: {status}")
        if status in (REPARO_ADIADO_JOGO, REPARO_ADIADO_STEAM):
            return 3
        return 1 if status == REPARO_ERRO else 0

    return _imprimir_relatorio(censo_do_wrapper(vdfs=args.vdf))


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
