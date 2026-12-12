from __future__ import annotations

import subprocess
from collections.abc import Sequence
from pathlib import Path
from typing import Literal

from hefesto_dualsense4unix.daemon.service_install import SERVICE_NORMAL
from hefesto_dualsense4unix.integrations.steam_launch_options import juntar_rotulos
from hefesto_dualsense4unix.utils import repo_files
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.repo_files import (
    bases_de_instalacao,
    encontrar_arquivo_do_repo,
)
from hefesto_dualsense4unix.utils.sd_notify import PRAZO_DA_PARTIDA_S
from hefesto_dualsense4unix.utils.single_instance import PRAZO_DO_DESLIGAMENTO_S

logger = get_logger(__name__)

DaemonStatus = Literal["online_systemd", "online_avulso", "iniciando", "mudando", "offline"]

MIGRAR_DEU_CERTO = (
    "Pronto — o Hefesto agora liga sozinho e volta sozinho se travar."
)
MIGRAR_NAO_DEU = (
    "Não consegui corrigir o modo de execução — veja os 'Detalhes "
    "técnicos' aqui embaixo."
)
PRAZO_DA_CONSULTA_S = 5.0
PRAZO_DE_DESLIGAR_A_MAQUINA_S = 30.0
VERBOS_QUE_DESLIGAM_A_MAQUINA = frozenset({"reboot", "poweroff"})

FOLGA_DO_START_S = 5.0
PRAZO_ESTOURADO_RC = 124


def prazo_do_systemctl(args: Sequence[str]) -> float:
    if args and args[0] == "restart":
        return PRAZO_DO_DESLIGAMENTO_S + PRAZO_DA_PARTIDA_S + FOLGA_DO_START_S
    if args and args[0] == "start":
        return PRAZO_DA_PARTIDA_S + FOLGA_DO_START_S
    if args and args[0] in VERBOS_QUE_DESLIGAM_A_MAQUINA:
        return PRAZO_DE_DESLIGAR_A_MAQUINA_S
    return PRAZO_DA_CONSULTA_S


_SYSTEMCTL_FAIL_MSG: dict[str, str] = {
    "start": "Não consegui ligar o Hefesto",
    "stop": "Não consegui desligar o Hefesto",
    "enable": "Não consegui deixar o Hefesto ligando sozinho",
    "disable": "Não consegui desligar o início automático",
}


MOTIVO_DA_CEGUEIRA_EM_PORTUGUES: dict[str, str] = {
    "sem_foco_x": (
        "a janela da frente é nativa do Wayland, e o Hefesto só enxerga as que "
        "passam pelo XWayland"
    ),
    "sem_conexao_x": "o Hefesto não conseguiu falar com o XWayland",
    "foco_sem_id": "o sistema não disse qual janela está na frente",
    "foco_sem_top_level": "a janela da frente não é a janela de um programa",
    "foco_discorda_do_net_active": (
        "o sistema deu duas respostas diferentes sobre qual janela está na frente"
    ),
    "erro_de_consulta": "deu erro ao perguntar qual janela está na frente",
    "sem_backend": (
        "neste sistema não há como perguntar qual janela está na frente"
    ),
    "cascata_wayland_sem_leitura": (
        "o Wayland deste computador não conta qual janela está na frente"
    ),
    "janela_sem_classe": "a janela da frente não se identifica",
    "backend_sem_motivo": "não sei dizer o motivo",
}

_BACKEND_EM_PORTUGUES: dict[str, str] = {
    "xlib": "pelo XWayland",
    "cosmic": "pelo COSMIC",
    "wlrctl": "pelo wlrctl",
    "null": "por nenhum caminho",
}

_PREFIXO_DETECCAO = "<b>Trocar de perfil ao abrir o jogo:</b> "


def _escapar_markup(texto: str) -> str:
    return texto.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def descrever_deteccao_de_janela(state: object) -> str:
    if not isinstance(state, dict) or "window_detect_backend" not in state:
        return (
            _PREFIXO_DETECCAO
            + "não consegui ler — o Hefesto pode estar desligado."
        )
    backend = state.get("window_detect_backend")
    if not isinstance(backend, str) or backend in ("", "null"):
        return (
            _PREFIXO_DETECCAO
            + '<span foreground="#ffb86c">não funciona neste sistema</span> — o '
            "Hefesto não tem como saber qual janela está na frente, então o "
            "perfil não troca sozinho. Troque pela aba Perfis ou por PS + D-pad."
        )
    vendo = bool(state.get("window_detect_seeing"))
    if vendo:
        classe = state.get("window_detect_current_class")
        onde = (
            f" (na frente agora: {_escapar_markup(classe)})"
            if isinstance(classe, str) and classe and classe != "unknown"
            else ""
        )
        return (
            _PREFIXO_DETECCAO
            + f'<span foreground="#50fa7b">funcionando</span>{onde}.'
        )
    motivo = state.get("window_detect_reason")
    frase = (
        MOTIVO_DA_CEGUEIRA_EM_PORTUGUES.get(motivo)
        if isinstance(motivo, str)
        else None
    )
    if frase is None and isinstance(motivo, str) and motivo:
        frase = f"motivo: {_escapar_markup(motivo)}"
    if frase is None:
        frase = MOTIVO_DA_CEGUEIRA_EM_PORTUGUES["backend_sem_motivo"]
    caminho = _BACKEND_EM_PORTUGUES.get(backend, f"por {_escapar_markup(backend)}")
    nome_do_caminho = caminho.split(" ", 1)[-1]
    onde_procura = (
        "" if nome_do_caminho in frase else f" O Hefesto procura {caminho}."
    )
    return (
        _PREFIXO_DETECCAO
        + f'<span foreground="#ffb86c">sem ver a janela agora</span> — {frase}.'
        f"{onde_procura} Enquanto está assim, o perfil não troca sozinho."
    )


def _apply_result_count(value: object) -> int:
    if isinstance(value, bool):
        return 0
    if isinstance(value, int):
        return max(value, 0)
    if isinstance(value, (list, tuple, set)):
        return len(value)
    return 0


def format_steam_janela_recusa(janela: object) -> str | None:
    if janela == "ok":
        return None
    if janela == "jogo_aberto":
        return (
            "Tem um jogo aberto — não fecho a Steam agora (você perderia o "
            "progresso não salvo). Feche o jogo e clique de novo. Nada foi "
            "mudado."
        )
    if janela == "nao_fechou":
        return (
            "A Steam não fechou — não mexi em nada. Com a Steam viva a mudança "
            "seria perdida, porque a Steam regrava o arquivo ao sair. "
            "Feche-a pela própria Steam e clique de novo."
        )
    return (
        "Não consegui mexer nos arquivos da Steam — resposta inesperada; "
        "veja os 'Detalhes técnicos'."
    )


def _frase_steam_input(
    rc: int, tag: str | None, jogos: Sequence[str] | None = None
) -> str:
    if tag == "recusado-jogo-aberto":
        return "NÃO mudou — havia um jogo aberto."
    if tag == "adiado-steam-aberta":
        return "NÃO mudou — a Steam continuou aberta."
    if tag == "steam-nao-fechou":
        return "NÃO mudou — a Steam não fechou."
    if rc != 0 or tag == "erro":
        return f"NÃO mudou — a correção falhou (erro {rc})."
    if tag == "nada-a-fazer":
        return "já estava do jeito certo."
    if tag == "aplicado":
        if jogos:
            sujeito = "esse jogo não está" if len(jogos) == 1 else "esses jogos não estão"
            return (
                f"o controle de {juntar_rotulos(jogos)} voltou a ser entregue "
                f"pelo Hefesto, porque {sujeito} na sua lista de exceções."
            )
        if jogos is not None:
            return (
                "desliguei o ajuste geral da Steam que assume o controle em "
                "todo jogo; nenhum jogo da sua lista de exceções foi tocado."
            )
        return (
            "o controle voltou a ser entregue pelo Hefesto nos jogos fora da "
            "sua lista de exceções."
        )
    return "a correção rodou sem erro (versão antiga do script, sem confirmação)."


DO_JOGO = "jogo"


BASES_DE_INSTALACAO: tuple[Path, ...] = bases_de_instalacao()


def esta_instalacao_e_um_checkout() -> bool:
    return repo_files.esta_instalacao_e_um_checkout(BASES_DE_INSTALACAO)


def como_atualizar_esta_instalacao() -> str:
    from hefesto_dualsense4unix.integrations.storm_doctor import gesto_de_atualizar

    return gesto_de_atualizar(e_checkout=esta_instalacao_e_um_checkout())


def frase_sem_o_proton_pinado() -> str:
    return (
        "Esta instalação ainda não tem o Proton pinado — "
        f"{como_atualizar_esta_instalacao()}."
    )


def _tag_do_script(saida: object) -> str | None:
    from hefesto_dualsense4unix.app.actions.emulation_actions import (
        steam_input_result_tag,
    )

    return steam_input_result_tag(saida if isinstance(saida, str) else "")


def _jogos_do_relatorio(bruto: object) -> list[str] | None:
    if isinstance(bruto, list) and all(isinstance(x, str) for x in bruto):
        return list(bruto)
    return None


def medir_jogos_com_steam_input() -> list[str] | None:
    try:
        from hefesto_dualsense4unix.app.actions.emulation_actions import (
            EmulationActionsMixin,
        )
        from hefesto_dualsense4unix.integrations.steam_launch_options import (
            rotulo_do_jogo,
        )

        return [
            rotulo_do_jogo(appid)
            for appid in EmulationActionsMixin._steam_input_appids_ligados()
        ]
    except Exception as exc:  # pragma: no cover
        logger.warning("steam_input_medicao_falhou", erro=str(exc))
        return None


GUARDA_STEAM_INPUT_TIMER = "hefesto-steam-input-guard.timer"

_GUARDA_PROPRIEDADES = (
    "LoadState",
    "UnitFileState",
    "ActiveState",
    "SubState",
    "NextElapseUSecMonotonic",
    "NextElapseUSecRealtime",
)

_GUARDA_HABILITADO = frozenset({"enabled", "enabled-runtime"})


def interpretar_guarda_do_steam_input(saida: object) -> tuple[str, str] | None:
    if not isinstance(saida, str) or not saida.strip():
        return None
    campos: dict[str, str] = {}
    for linha in saida.splitlines():
        chave, sep, valor = linha.partition("=")
        if sep:
            campos[chave.strip()] = valor.strip()
    if not campos:
        return None
    if campos.get("LoadState") != "loaded":
        return None
    if campos.get("UnitFileState") not in _GUARDA_HABILITADO:
        return None

    realtime = campos.get("NextElapseUSecRealtime", "")
    monotonic = campos.get("NextElapseUSecMonotonic", "")
    vivo = bool(realtime and realtime != "n/a") or bool(
        monotonic and monotonic not in {"n/a", "infinity", "0"}
    )
    if vivo:
        return None

    from hefesto_dualsense4unix.integrations import storm_doctor

    if campos.get("ActiveState") != "active":
        motivo = "está habilitada, mas não está rodando"
    else:
        motivo = "consta ligada, mas não tem próximo disparo"
    return (
        storm_doctor.WARN,
        "Steam Input: a rede de segurança "
        f"{motivo} — a Steam pode religar a entrada Steam nos jogos e nada vai "
        f"desfazer. {storm_doctor.PREFIXO_DA_CURA}{como_atualizar_esta_instalacao()}.",
    )


def medir_guarda_do_steam_input() -> tuple[str, str] | None:
    try:
        result = subprocess.run(
            [
                "systemctl",
                "--user",
                "show",
                GUARDA_STEAM_INPUT_TIMER,
                *[f"--property={nome}" for nome in _GUARDA_PROPRIEDADES],
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=5,
        )
    except (FileNotFoundError, subprocess.SubprocessError) as exc:
        logger.debug("guarda_steam_input_indisponivel", erro=str(exc))
        return None
    return interpretar_guarda_do_steam_input(result.stdout)


def interpretar_prontuario_dos_jogos(censo: object) -> tuple[str, str] | None:
    from hefesto_dualsense4unix.integrations.storm_doctor import PREFIXO_DA_CURA

    jogos = getattr(censo, "jogos", None)
    if not jogos:
        return None
    divergentes = [j for j in jogos if getattr(j, "ponte_divergente", False)]
    if not divergentes:
        return None
    nomes = ", ".join(str(getattr(j, "nome", "?")) for j in divergentes[:3])
    resto = f" e mais {len(divergentes) - 3}" if len(divergentes) > 3 else ""
    dele = "dele" if len(divergentes) == 1 else "de cada um"
    return (
        "[WARN]",
        f"O Steam Input de {nomes}{resto} mudou: confira o perfil {dele} na aba Perfis. "
        "A caixinha do Steam Input foi marcada ou desmarcada depois que o Hefesto "
        "confirmou que o jogo funcionava. "
        f"{PREFIXO_DA_CURA}abra o perfil {dele} na aba Perfis e "
        "confira a caixinha do Steam Input.",
    )


def frase_do_anti_storm(controles: int | None) -> str:
    if not controles:
        return ""
    return (
        "A cura anti-storm do áudio já é persistente (install) — reconecte o "
        "controle para a cura pegar nesta sessão."
    )


def format_fix_safe_result(relatorio: object) -> str:
    if not isinstance(relatorio, dict):
        return (
            "Não consegui aplicar as correções — resposta inesperada; veja "
            "os 'Detalhes técnicos'."
        )
    if not relatorio.get("ran") and relatorio.get("missing"):
        return "Não encontrei os scripts de correção nesta instalação."
    partes = ["Correções aplicadas (sem senha)."]
    bruto = relatorio.get("steam_input")
    if isinstance(bruto, tuple) and len(bruto) == 2:
        rc, saida = bruto
        tag = _tag_do_script(saida)
        jogos = _jogos_do_relatorio(relatorio.get("steam_input_jogos"))
        if tag in ("adiado-steam-aberta", "recusado-jogo-aberto"):
            partes.append(
                "Só o Steam Input NÃO foi desligado: "
                + _frase_steam_input(int(rc), tag, jogos)
                + " Feche a Steam e dê o duplo clique em «Permitir correções automáticas» "
                "de novo."
            )
        else:
            partes.append("Steam Input: " + _frase_steam_input(int(rc), tag, jogos))
    return " ".join(partes)


def format_game_broken_result(*, status: str, appid: object = None) -> str:
    if status == "sem_jogo":
        return (
            "Não descobri qual é o jogo. Abra o jogo pela Steam (de "
            "preferência deixe-o aberto) e clique de novo."
        )
    if status == "appid_invalido":
        return "Não consegui identificar o jogo — nada foi anotado."
    if status == "erro":
        return (
            "Não consegui anotar este jogo — veja os 'Detalhes técnicos'."
        )
    resto = (
        " Feche e abra o jogo de novo: nele os controles físicos ficam "
        "escondidos e o jogo passa a ver só os do Hefesto — você não precisa "
        "configurar nada na Steam, e a marca sobrevive a reiniciar a "
        "máquina. Se ainda assim o jogo não responder, o guia é "
        "docs/usage/jogos-e-mascaras.md."
    )
    if status == "ja_estava":
        return (
            f"O jogo {appid} já estava marcado — nele o controle físico já "
            f"fica escondido, sem o controle dobrado.{resto}"
        )
    return (
        f"Anotei: no jogo {appid} o controle físico fica escondido e o jogo "
        f"vê só os do Hefesto, sem o controle dobrado — e a sua cor, os seus "
        f"jogadores e os seus gatilhos continuam valendo.{resto}"
    )


_RECUSAS_DO_PROTON: dict[str, str] = {
    "jogo_da_steam_aberto": (
        "NÃO travei nada — havia um jogo aberto. Feche o jogo e clique de novo."
    ),
    "steam_aberta": (
        "NÃO travei nada — a Steam continuou aberta. Feche a Steam e clique "
        "de novo."
    ),
    "outra_trava_em_curso": (
        "NÃO travei nada — outro processo do Hefesto estava mexendo na "
        "configuração da Steam (o vigia da Steam ou o instalador). Clique de "
        "novo em seguida."
    ),
}

_RECUSA_DO_PROTON_SEM_MOTIVO = (
    "NÃO travei nada — a Steam recusou a mudança; veja os "
    "'Detalhes técnicos'."
)


def _frase_de_recusa_do_proton(result: dict[str, object]) -> str | None:
    if result.get("status") != "recusado":
        return None
    motivo = result.get("reason")
    if motivo == "pino_ausente":
        return frase_sem_o_proton_pinado()
    if isinstance(motivo, str) and motivo in _RECUSAS_DO_PROTON:
        return _RECUSAS_DO_PROTON[motivo]
    return _RECUSA_DO_PROTON_SEM_MOTIVO


def format_proton_lock_result(result: object) -> str:
    if not isinstance(result, dict):
        return (
            "Não consegui travar o Proton — resposta inesperada; veja os "
            "'Detalhes técnicos'."
        )
    recusa = _frase_de_recusa_do_proton(result)
    if recusa is not None:
        return recusa
    locked = _apply_result_count(result.get("locked", result.get("applied")))
    skipped = _apply_result_count(result.get("skipped"))
    errors = _apply_result_count(result.get("errors"))
    tool = result.get("tool")
    tool_txt = f" ({tool})" if isinstance(tool, str) and tool else ""
    if locked:
        msg = (
            f"Pronto — {locked} jogo(s) travados no Proton validado"
            f"{tool_txt}; atualizações da Steam não trocam mais a versão "
            "(backup do arquivo da Steam feito)."
        )
    elif errors == 0:
        msg = (
            f"Nada a mudar — os jogos já estão no Proton validado{tool_txt} "
            "(ou não encontrei jogos da Steam neste computador)."
        )
    else:
        msg = "Nenhum jogo foi alterado."
    if skipped:
        msg += f" {skipped} jogo(s) ficaram como estavam."
    if errors:
        msg += (
            f" Atenção: {errors} jogo(s) falharam — veja os "
            "'Detalhes técnicos'."
        )
    return msg


ESTADOS_COM_DAEMON_DE_PE: frozenset[str] = frozenset(
    {"online_systemd", "online_avulso", "iniciando", "mudando"}
)


def find_repo_file(relpath: str) -> Path | None:
    return encontrar_arquivo_do_repo(relpath, bases=BASES_DE_INSTALACAO)


def read_daemon_pid() -> int | None:
    try:
        from hefesto_dualsense4unix.utils.single_instance import quem_segura_a_vez
    except Exception:
        return None
    return quem_segura_a_vez("daemon")


def daemon_pid_alive() -> bool:
    return read_daemon_pid() is not None


def invoke_systemctl(
    args: list[str],
    *,
    capture: bool = False,
    check: bool = False,
) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(
            ["systemctl", "--user", *args],
            capture_output=capture,
            text=True,
            check=check,
            timeout=prazo_do_systemctl(args),
        )
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(args, PRAZO_ESTOURADO_RC, "", "")
    except (FileNotFoundError, subprocess.SubprocessError):
        return None


def systemctl_oneline(args: list[str]) -> str:
    result = invoke_systemctl(args, capture=True, check=False)
    if result is None:
        return ""
    return (result.stdout or "").strip().splitlines()[:1][0] if result.stdout.strip() else ""


def systemctl_status_text(unit: str) -> str:
    result = invoke_systemctl(
        ["status", unit, "--no-pager", "-n", "0"], capture=True, check=False
    )
    if result is None:
        return "(systemctl indisponível)"
    return (result.stdout or "") + (result.stderr or "")


def is_service_active() -> str:
    result = invoke_systemctl(["is-active", SERVICE_NORMAL], capture=True, check=False)
    if result is None:
        return ""
    return (result.stdout or "").strip()


def daemon_status() -> DaemonStatus:
    estado_da_unit = systemctl_oneline(["is-active", SERVICE_NORMAL])
    if estado_da_unit == "activating":
        return "iniciando"
    if estado_da_unit in ("deactivating", "reloading"):
        return "mudando"
    systemd_active = estado_da_unit == "active"
    pid = read_daemon_pid()
    process_alive: bool
    if pid is not None:
        try:
            from hefesto_dualsense4unix.utils.single_instance import is_alive
            process_alive = is_alive(pid)
        except Exception:
            process_alive = False
    else:
        process_alive = False

    if systemd_active and process_alive:
        return "online_systemd"
    if not systemd_active and process_alive:
        return "online_avulso"
    if systemd_active and not process_alive:
        return "iniciando"
    return "offline"
