from __future__ import annotations

import argparse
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
from hefesto_dualsense4unix.utils.saida_do_diario import escreve_no_diario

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
    appid: str
    rotulo: str
    opcoes: str | None
    motivo: str
    vdf: str


@dataclass(frozen=True)
class Censo:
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
        return [j for j in self.faltantes if j.motivo == MOTIVO_REGRESSAO]

    @property
    def novos(self) -> list[JogoSemWrapper]:
        return [j for j in self.faltantes if j.motivo == MOTIVO_NOVO]

    @property
    def intocaveis(self) -> list[JogoSemWrapper]:
        return [j for j in self.faltantes if j.motivo == MOTIVO_ESTENDIDO]

    @property
    def reparaveis(self) -> list[JogoSemWrapper]:
        return [j for j in self.faltantes if j.motivo != MOTIVO_ESTENDIDO]

    def como_dicionario(self) -> dict[str, object]:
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
    base = home or Path.home()
    xdg = os.environ.get("XDG_STATE_HOME", "").strip()
    state_home = Path(xdg) if xdg and home is None else base / ".local/state"
    return state_home / "hefesto-dualsense4unix" / REGISTRO_BASENAME


def ler_registro(path: Path | None = None, home: Path | None = None) -> dict[str, str]:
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
    return _frase_do_aviso(censo, com_o_aviso=True)


def frase_do_aviso_curta(censo: Censo) -> str:
    if not censo.regressoes:
        return ""
    return _frase_do_aviso(censo, com_o_aviso=False)


def _frase_do_aviso(censo: Censo, *, com_o_aviso: bool) -> str:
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


def _imprimir_relatorio(censo: Censo, *, so_o_que_mudou: bool = False) -> int:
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
        quieto = args.so_o_que_mudou or escreve_no_diario()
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
