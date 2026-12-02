"""Persistência de sessão — a escolha do usuário, e os flags que atravessam o reboot.

A ESCOLHA DO USUÁRIO TEM DOIS CAMPOS E UM DONO (`D-2909-O-HEFESTO-ABRE-NA-ESCOLHA-DO-USUARIO`,
O-HEFESTO-ABRE-NO-ULTIMO-PERFIL-E-O-FREESTYLE-DIZ-A-VERDADE-01, 01/10/2026). O
`freestyle_ligado.flag` diz se o Freestyle manda; o `session.json` guarda o
último perfil que o USUÁRIO ativou, fora o Freestyle. Quem responde «qual é a escolha
do usuário» é :func:`a_escolha_do_usuario`, e quem a grava é :func:`gravar_a_escolha` — só
o gesto do usuário (`ProfileManager.activate(origin="manual")`) chega lá; o
autoswitch, o lançamento, o restauro e o «Aplicar» não tocam em nenhum dos dois.

O `active_profile.txt` é ESPELHO da resposta (o Freestyle quando ligado),
escrito pelo mesmo escritor, para o `profile save --from-active` da CLI. Ninguém
o lê para decidir. Até 01/10 o boot o lia, e ele vencia o `session.json` na
divergência: era o seed de migração de julho, cuja convergência já aconteceu.

O `store.active_profile` do daemon (publicado por `daemon.status`/`state_full`)
é o perfil que VALE agora — outra pergunta: o jogo aberto entra por cima da
escolha e FICA, até no reinício (:func:`lembrar_o_ultimo_jogo`), até outra escolha ou outro jogo.

Nunca propaga exceção: falha silenciosa em ambos os sentidos.
"""
from __future__ import annotations

import contextlib
import itertools
import json
import os
import time
from collections.abc import Callable, Iterator, Mapping
from contextvars import ContextVar
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any

from hefesto_dualsense4unix.utils.escrita_inteira import (
    escrever_inteiro,
    esperar_a_fila,
    gravar_sem_parar_o_laco,
    no_fio_do_laco,
)
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.nomes_gravados import MARCA_DA_ESCOLHA, MARCA_DA_ESCOLHA_ANTIGA
from hefesto_dualsense4unix.utils.xdg_paths import config_dir

logger = get_logger(__name__)

_SESSION_FILE = "session.json"
_PROFILE_KEY = "last_profile"
_ACTIVE_MARKER_FILE = "active_profile.txt"


@dataclass(frozen=True)
class _BandeirasLidas:
    textos: dict[str, str | None]
    entregar: Callable[[Callable[[], None]], Any]


_BANDEIRAS_LIDAS: ContextVar[_BandeirasLidas | None] = ContextVar("bandeiras_lidas", default=None)

_FALHAS_DO_PEDIDO: ContextVar[list[str] | None] = ContextVar("falhas_do_pedido", default=None)


@contextlib.contextmanager
def contando_as_falhas_de_gravacao() -> Iterator[list[str]]:
    """Neste contexto, a gravação de marca que falha põe o nome do evento na lista devolvida."""
    falhas: list[str] = []
    marca = _FALHAS_DO_PEDIDO.set(falhas)
    try:
        yield falhas
    finally:
        _FALHAS_DO_PEDIDO.reset(marca)


def _anotar_a_falha(evento: str) -> None:
    falhas = _FALHAS_DO_PEDIDO.get()
    if falhas is not None:
        falhas.append(evento)


def _texto_no_disco(nome: str) -> str | None:
    caminho = config_dir() / nome
    return caminho.read_text(encoding="utf-8") if caminho.exists() else None


def _escrever_no_disco(nome: str, texto: str | None) -> None:
    caminho = config_dir(ensure=True) / nome
    if texto is None:
        caminho.unlink(missing_ok=True)
    else:
        escrever_inteiro(caminho, texto)


def _escrever_sem_levantar(nome: str, texto: str | None) -> None:
    try:
        _escrever_no_disco(nome, texto)
    except Exception as exc:
        logger.warning("bandeira_nao_gravada", bandeira=nome, err=str(exc))
        _anotar_a_falha("bandeira_nao_gravada")


def _ler_a_bandeira(nome: str) -> str | None:
    """O texto da bandeira, `None` sem arquivo; com as bandeiras lidas, de memória."""
    lidas = _BANDEIRAS_LIDAS.get()
    return _texto_no_disco(nome) if lidas is None else lidas.textos.get(nome)


def _escrever_a_bandeira(nome: str, texto: str | None) -> None:
    """Grava a bandeira, e `None` a apaga; com as bandeiras lidas, por quem as abriu."""
    lidas = _BANDEIRAS_LIDAS.get()
    if lidas is None:
        _escrever_no_disco(nome, texto)
        return
    lidas.textos[nome] = texto
    lidas.entregar(partial(_escrever_sem_levantar, nome, texto))


def ler_as_bandeiras_do_modo() -> dict[str, str | None]:
    """O que `com_as_bandeiras_lidas` precisa. Espera o disco; a que não se lê vale como ausente."""
    textos: dict[str, str | None] = {}
    for nome in (_MOUSE_EMULATION_FLAG_FILE, _GAMEPAD_EMULATION_FLAG_FILE,
                 _GAMEPAD_DISABLED_FLAG_FILE):
        try:
            textos[nome] = _texto_no_disco(nome)
        except Exception as exc:
            logger.debug("bandeira_nao_lida", bandeira=nome, err=str(exc))
            textos[nome] = None
    return textos


@contextlib.contextmanager
def com_as_bandeiras_lidas(
    textos: Mapping[str, str | None], entregar: Callable[[Callable[[], None]], Any]
) -> Iterator[None]:
    """Neste contexto, as bandeiras do modo se leem de `textos` e gravam por `entregar`, na ordem.

    Quem está no laço e não pode tocar o disco (o arme do lançamento) as leu antes, fora dele.
    """
    marca = _BANDEIRAS_LIDAS.set(_BandeirasLidas(dict(textos), entregar))
    try:
        yield
    finally:
        _BANDEIRAS_LIDAS.reset(marca)


class _Gravacao:
    gravou: bool = True


@contextlib.contextmanager
def _gravando(evento: str, **campos: Any) -> Iterator[_Gravacao]:
    """O gravador único das marcas: o erro do corpo vira ``warning`` e ``gravou`` fica falso."""
    gravacao = _Gravacao()
    try:
        yield gravacao
    except Exception as exc:
        gravacao.gravou = False
        logger.warning(evento, err=str(exc), **campos)
        _anotar_a_falha(evento)


def _session_path() -> Path:
    return config_dir(ensure=True) / _SESSION_FILE


def save_last_profile(name: str) -> bool:
    """Persiste o nome do último perfil ativado em session.json. ``False`` = não gravou."""
    with _gravando("session_save_failed", last_profile=name) as gravacao:
        path = _session_path()
        escrever_inteiro(path, json.dumps({_PROFILE_KEY: name}, ensure_ascii=False))
        logger.debug("session_saved", last_profile=name)
    return gravacao.gravou


def load_last_profile() -> str | None:
    """Retorna o nome do último perfil salvo, ou None se não houver."""
    path = _session_path()
    try:
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw)
        name = data.get(_PROFILE_KEY)
        if isinstance(name, str) and name.strip():
            logger.debug("session_loaded", last_profile=name)
            return name.strip()
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        pass
    except Exception as exc:
        logger.debug("session_load_failed", err=str(exc))
    return None


def save_active_marker(name: str) -> bool:
    """Escreve `active_profile.txt`, o espelho da escolha. ``False``: não gravou."""
    from hefesto_dualsense4unix.utils.xdg_paths import config_dir as _config_dir

    with _gravando("active_marker_write_failed", profile=name) as gravacao:
        marker = _config_dir(ensure=True) / _ACTIVE_MARKER_FILE
        escrever_inteiro(marker, name + "\n")
        logger.debug("active_marker_saved", profile=name)
    return gravacao.gravou


def read_active_marker() -> str | None:
    """Lê `active_profile.txt`, ou None se ausente/vazio."""
    from hefesto_dualsense4unix.utils.xdg_paths import config_dir as _config_dir

    try:
        marker = _config_dir() / _ACTIVE_MARKER_FILE
        if not marker.exists():
            return None
        content = marker.read_text(encoding="utf-8").strip()
        return content or None
    except Exception:
        return None


def _e_o_freestyle(nome: object) -> bool:
    """O nome aponta o Freestyle? Pelo slug, como `profiles.manager.e_o_freestyle`."""
    from hefesto_dualsense4unix.profiles.loader import SLUG_DO_PADRAO
    from hefesto_dualsense4unix.profiles.slug import mesmo_slug

    return isinstance(nome, str) and mesmo_slug(nome, SLUG_DO_PADRAO)


def _o_perfil_carrega(nome: str) -> bool:
    """Há arquivo para este nome? Pelo dono de «nome vira arquivo», sem semear."""
    from hefesto_dualsense4unix.profiles.loader import arquivo_do_perfil

    try:
        return arquivo_do_perfil(nome) is not None
    except Exception:
        return False


def a_escolha_do_usuario(*, freestyle_ligado: bool | None = None) -> str | None:
    """A escolha do usuário: o Freestyle ligado, ou o último perfil que o usuário ativou."""
    from hefesto_dualsense4unix.profiles.loader import NOME_DO_PADRAO

    try:
        ligado = load_freestyle_ligado() if freestyle_ligado is None else freestyle_ligado
        if ligado and _o_perfil_carrega(NOME_DO_PADRAO):
            return NOME_DO_PADRAO
        nome = load_last_profile()
        if nome and not _e_o_freestyle(nome) and _o_perfil_carrega(nome):
            return nome
    except Exception as exc:
        logger.debug("a_escolha_do_usuario_ilegivel", err=str(exc))
    return None


def resolve_boot_profile() -> str | None:
    """O nome que o boot restaura — a escolha do usuário (:func:`a_escolha_do_usuario`)."""
    return a_escolha_do_usuario()


def _apagar_o_espelho() -> None:
    from hefesto_dualsense4unix.utils.xdg_paths import config_dir as _config_dir

    with contextlib.suppress(Exception):
        (_config_dir() / _ACTIVE_MARKER_FILE).unlink(missing_ok=True)


def espelhar_a_escolha() -> None:
    """O `active_profile.txt` passa a dizer a escolha de agora; sem escolha, sai."""
    nome = a_escolha_do_usuario()
    if nome:
        save_active_marker(nome)
    else:
        _apagar_o_espelho()


def gravar_a_escolha(nome: str) -> None:
    """O escritor único da escolha do usuário: o `session.json` e o espelho.

    O gesto do usuário é o que vem depois do último jogo, então a memória dele sai
    (:func:`lembrar_o_ultimo_jogo`): o boot seguinte abre no que o usuário ativou.
    """
    if not _e_o_freestyle(nome):
        save_last_profile(nome)
    esquecer_o_ultimo_jogo()
    espelhar_a_escolha()


_ULTIMO_JOGO_FILE = "ultimo_jogo.json"
_ULTIMO_JOGO_KEY = "perfil"


def _ultimo_jogo_path() -> Path:
    return config_dir(ensure=True) / _ULTIMO_JOGO_FILE


_PEDIDOS_DO_ULTIMO_JOGO = itertools.count()
_PRAZO_DA_FILA_S = 5.0


def _o_ultimo_jogo_fora_do_laco(trabalho: Callable[[], None]) -> None:
    """Roda a gravação ou o apagar do último jogo sem parar o laço, e na ordem dos pedidos.

    No fio de um laço do ``asyncio`` o trabalho vai para o gravador, com uma chave por pedido: a
    fila não funde pedidos (o esquecer de um nome não pode engolir o lembrar de outro) e a ordem
    em que o laço pediu é a do disco. Fora de um laço o trabalho roda aqui, depois dos pedidos
    que o laço deixou na fila, para que o último pedido seja o último no disco.
    """
    if no_fio_do_laco():
        gravar_sem_parar_o_laco(f"ultimo_jogo:{next(_PEDIDOS_DO_ULTIMO_JOGO)}", trabalho)
        return
    esperar_a_fila(_PRAZO_DA_FILA_S)
    trabalho()


def lembrar_o_ultimo_jogo(nome: str) -> None:
    """Grava o perfil do último jogo, o que o boot restaura antes da escolha.

    D-1410-O-PERFIL-FICA-NO-ULTIMO-JOGO (14/10/2026): o controle fica
    sempre com o perfil do último jogo aberto ou ativado, até o usuário mudar ou
    outro jogo iniciar, e o reinício do serviço não é mudança do usuário. Medido no
    mesmo dia: o daemon reiniciou e subiu na escolha à mão (o perfil de outro jogo),
    com o gamepad desligado, por cima do perfil do jogo que valia. Quem grava é
    o autoswitch e o lançamento; quem apaga é o gesto do usuário
    (:func:`gravar_a_escolha`) e o perfil apagado (`manager.esquecer_o_perfil_apagado`).
    """
    if not isinstance(nome, str) or not nome.strip() or _e_o_freestyle(nome):
        return
    limpo = nome.strip()

    def gravar() -> None:
        try:
            conteudo = json.dumps({_ULTIMO_JOGO_KEY: limpo}, ensure_ascii=False)
            escrever_inteiro(_ultimo_jogo_path(), conteudo)
            logger.info("o_ultimo_jogo_lembrado", perfil=limpo)
        except Exception as exc:
            logger.warning("o_ultimo_jogo_nao_gravado", perfil=limpo, err=str(exc))

    _o_ultimo_jogo_fora_do_laco(gravar)


def _ultimo_jogo_cru() -> str | None:
    try:
        data = json.loads((config_dir() / _ULTIMO_JOGO_FILE).read_text(encoding="utf-8"))
        nome = data.get(_ULTIMO_JOGO_KEY) if isinstance(data, dict) else None
        if isinstance(nome, str) and nome.strip():
            return nome.strip()
    except (OSError, ValueError) as exc:
        logger.debug("ultimo_jogo_ilegivel", err=str(exc))
    return None


def o_ultimo_jogo() -> str | None:
    """O perfil do último jogo, se ele ainda carrega e não é o Freestyle."""
    nome = _ultimo_jogo_cru()
    if nome and not _e_o_freestyle(nome) and _o_perfil_carrega(nome):
        return nome
    return None


def esquecer_o_ultimo_jogo(nome: str | None = None) -> None:
    """Apaga a memória do último jogo — toda, ou só se a memória aponta `nome` (pelo slug).

    No fio de um laço o apagar roda no gravador, depois dos pedidos que o laço fez antes.
    """
    from hefesto_dualsense4unix.profiles.slug import mesmo_slug

    def apagar() -> None:
        atual = _ultimo_jogo_cru()
        if atual is None:
            return
        if nome is not None and atual != nome and not mesmo_slug(atual, nome):
            return
        try:
            (config_dir() / _ULTIMO_JOGO_FILE).unlink(missing_ok=True)
        except OSError as exc:
            logger.warning("o_ultimo_jogo_nao_esquecido", perfil=atual, err=str(exc))
            return
        logger.info("o_ultimo_jogo_esquecido", perfil=atual)

    _o_ultimo_jogo_fora_do_laco(apagar)


def o_jogo_em_cena_no_disco() -> int | None:
    """O appid do jogo aberto AGORA pela sessão do wrapper, lida sem o serviço: ou ``None``.

    O marcador `last_run` fresco, com o pid vivo e sem `last_exit` mais novo: a primeira evidência
    do `Daemon.appid_em_cena` (`lifecycle._o_appid_da_evidencia`), a única que se lê do disco sem
    abrir `/proc` nem `/sys`. A tela pergunta isto a cada tique, no fio da janela
    (`O-FIO-DA-JANELA-NUNCA-ESPERA-01`), e a varredura de processos da Steam, que o serviço faz
    para o jogo que não passou pelo wrapper, ficaria proibida ali. O que só a varredura vê, o
    serviço de pé diz (a perna do daemon, e a espera do rodapé). Nunca levanta.
    """
    try:
        from hefesto_dualsense4unix.daemon.launch_env import (
            pid_is_alive,
            read_last_exit_marker,
            read_last_exit_pid,
            read_last_run_marker,
            read_last_run_pid,
            wrapper_game_running,
        )

        marcador = read_last_run_marker()
        if marcador is None:
            return None
        pid = read_last_run_pid()
        vivo = wrapper_game_running(
            marker=marcador,
            exit_marker=read_last_exit_marker(),
            pid_alive=pid_is_alive(pid),
            marker_pid=pid,
            exit_pid=read_last_exit_pid(),
        )
        return int(marcador[0]) if vivo else None
    except Exception as exc:
        logger.debug("o_jogo_em_cena_ilegivel", err=str(exc))
        return None


def _o_perfil_do_jogo(appid: int) -> str | None:
    """O nome do perfil que é a regra do jogo, ou `None` (sem o Freestyle)."""
    from hefesto_dualsense4unix.profiles.manager import perfil_do_appid

    do_jogo = perfil_do_appid(appid)
    if do_jogo is None or _e_o_freestyle(do_jogo.name):
        return None
    return str(do_jogo.name)


def o_nome_que_o_boot_restaura(
    *, freestyle_ligado: bool, appid_em_cena: int | None,
    perfil_do_jogo: Callable[[int], str | None] = _o_perfil_do_jogo,
) -> str | None:
    """O perfil que vale quando o serviço não diz: o Freestyle ligado, o jogo em cena, o último
    jogo e, só então, a escolha do usuário.

    O DONO ÚNICO da pergunta que o boot do serviço (`daemon.connection`) e a tela com o serviço
    calado (:func:`o_nome_que_vale_sem_o_servico`) fazem — `D-3009-O-REINICIO-COM-O-JOGO-ABERTO-
    NASCE-NO-PERFIL-DO-JOGO`. O boot passa a memória do botão e o `appid_em_cena` do sinal. O
    Freestyle desligado nunca volta; sem perfil legível, `None`. Levanta só o que os donos de baixo
    levantam.
    """
    from hefesto_dualsense4unix.profiles.loader import NOME_DO_PADRAO

    if freestyle_ligado:
        return NOME_DO_PADRAO
    if appid_em_cena is not None and (do_jogo := perfil_do_jogo(appid_em_cena)) is not None:
        return do_jogo
    if (ultimo := o_ultimo_jogo()) is not None:
        return ultimo
    nome = resolve_boot_profile()
    if _e_o_freestyle(nome):
        nome = a_escolha_do_usuario(freestyle_ligado=False)
    if not nome or _e_o_freestyle(nome):
        return None
    return nome


_PERFIL_DO_JOGO_LEMBRADO: list[tuple[Any, str | None]] = [(None, None)]


def _o_perfil_do_jogo_lembrado(appid: int) -> str | None:
    """:func:`_o_perfil_do_jogo`, lembrado enquanto a pasta de perfis não muda.

    A tela pergunta a cada tique; ler os perfis todos custa dezenas de milissegundos (41 perfis:
    64 ms), no fio da janela. A chave é o appid, a pasta e o `mtime` da pasta (a gravação de
    perfil é por troca de arquivo, que o muda).
    """
    from hefesto_dualsense4unix.utils.xdg_paths import profiles_dir

    try:
        pasta = profiles_dir()
        chave = (appid, str(pasta), pasta.stat().st_mtime_ns)
    except OSError:
        return _o_perfil_do_jogo(appid)
    lembrada, lembrado = _PERFIL_DO_JOGO_LEMBRADO[0]
    if lembrada == chave:
        return lembrado
    nome = _o_perfil_do_jogo(appid)
    _PERFIL_DO_JOGO_LEMBRADO[0] = (chave, nome)
    return nome


def o_nome_que_vale_sem_o_servico() -> str | None:
    """A pergunta do boot (:func:`o_nome_que_o_boot_restaura`), feita pela tela sem o serviço.

    O botão do Freestyle vem do `freestyle_ligado.flag` (só vale com o perfil no disco) e o jogo em
    cena, do disco (:func:`o_jogo_em_cena_no_disco`): o que o boot do serviço vai restaurar é o
    que a tela diz que vale, durante o reinício e fora dele.
    """
    from hefesto_dualsense4unix.profiles.loader import NOME_DO_PADRAO

    manda = load_freestyle_ligado() and _o_perfil_carrega(NOME_DO_PADRAO)
    return o_nome_que_o_boot_restaura(
        freestyle_ligado=manda, appid_em_cena=o_jogo_em_cena_no_disco(),
        perfil_do_jogo=_o_perfil_do_jogo_lembrado)


_relogio = time.monotonic

_REINICIO_ATE: list[float] = [0.0]

_REINICIO_SUBIU: list[bool] = [False]


def marcar_o_reinicio(prazo_s: float) -> None:
    """Acende a marca de «o serviço reinicia por gesto desta janela», por `prazo_s`.

    Só a janela que pediu o reinício a conhece (o Reiniciar da bandeja é outro processo). Nasce
    no pedido, com o serviço ainda parando e subindo: o estado que ele responde nessa fase não
    vale (:func:`reinicio_subiu`).
    """
    _REINICIO_ATE[0] = _relogio() + max(0.0, float(prazo_s))
    _REINICIO_SUBIU[0] = False


def marcar_que_o_servico_subiu(prazo_s: float) -> None:
    """O `restart` voltou: o serviço escuta, e a marca segue por `prazo_s` até o boot restaurar."""
    _REINICIO_ATE[0] = _relogio() + max(0.0, float(prazo_s))
    _REINICIO_SUBIU[0] = True


def encerrar_o_reinicio() -> None:
    """Apaga a marca do reinício em curso."""
    _REINICIO_ATE[0] = 0.0
    _REINICIO_SUBIU[0] = False


def reinicio_em_curso() -> bool:
    """A marca está acesa e o prazo não venceu?"""
    return _relogio() < _REINICIO_ATE[0]


def reinicio_subiu() -> bool:
    """Em reinício em curso, o `restart` já voltou? Só então o estado do serviço vale."""
    return reinicio_em_curso() and _REINICIO_SUBIU[0]


def esquecer_a_escolha(nome: str | None = None) -> None:
    """Zera o `last_profile` — todo, ou só se ele aponta `nome` (pelo slug)."""
    from hefesto_dualsense4unix.profiles.slug import mesmo_slug

    atual = load_last_profile()
    if atual is None:
        return
    if nome is not None and not mesmo_slug(atual, nome) and atual != nome:
        return
    path = _session_path()
    try:
        escrever_inteiro(path, b"{}")
        logger.info("a_escolha_do_usuario_esquecida", nome=atual)
    except Exception as exc:
        logger.debug("session_save_failed", err=str(exc))
    espelhar_a_escolha()


_MARCA_DA_ESCOLHA = MARCA_DA_ESCOLHA
_COPIA_DA_SESSAO = "session-antes-da-escolha.json"


def _so_o_freestyle_na_pasta() -> bool:
    """A pasta dos perfis não tem perfil além do Freestyle? Nunca levanta."""
    from hefesto_dualsense4unix.utils.xdg_paths import profiles_dir

    try:
        return all(_e_o_freestyle(arq.stem) for arq in profiles_dir().glob("*.json"))
    except OSError:
        return False


def _a_marca_antiga_ganha_o_nome_novo(base: Path, marca: Path) -> None:
    """A marca gravada com o nome de antes de 30/10/2026 se lê uma vez e passa ao nome novo."""
    antiga = base / MARCA_DA_ESCOLHA_ANTIGA
    with contextlib.suppress(OSError):
        if antiga.exists() and not marca.exists():
            os.replace(antiga, marca)
        antiga.unlink(missing_ok=True)
        (base / f"{MARCA_DA_ESCOLHA_ANTIGA}.lock").unlink(missing_ok=True)


def migrar_a_escolha_do_usuario() -> str | None:
    """Uma vez só, com marca: a máquina nova e a sessão que apontava o Freestyle."""
    import shutil

    from filelock import FileLock

    try:
        base = config_dir(ensure=True)
        marca = base / _MARCA_DA_ESCOLHA
        _a_marca_antiga_ganha_o_nome_novo(base, marca)
        if marca.exists():
            return None
        with FileLock(str(base / f"{_MARCA_DA_ESCOLHA}.lock")):
            if marca.exists():
                return None
            with contextlib.suppress(OSError):
                _o_cadeado_antigo_vira_freestyle(base)
            sessao = base / _SESSION_FILE
            flag = base / _FREESTYLE_LIGADO_FLAG_FILE
            if not sessao.exists() and not flag.exists() and _so_o_freestyle_na_pasta():
                save_freestyle_ligado(True)
                desfecho = "maquina_nova_nasce_acesa"
            elif not flag.exists() and _e_o_freestyle(load_last_profile()):
                shutil.copy2(sessao, base / _COPIA_DA_SESSAO)
                esquecer_a_escolha()
                desfecho = "freestyle_desligado_vira_sem_escolha"
            else:
                desfecho = "nada_a_mudar"
            espelhar_a_escolha()
            escrever_inteiro(marca, "done\n")
    except Exception as exc:
        logger.warning("a_escolha_do_usuario_nao_migrou", err=str(exc))
        return None
    logger.info("a_escolha_do_usuario_migrada", desfecho=desfecho)
    return desfecho


_PAUSED_FLAG_FILE = "paused.flag"


def save_paused_state(paused: bool) -> bool:
    """Persiste se o daemon está pausado (FEAT-DAEMON-PAUSE-RESUME-01). ``False`` = não gravou."""
    with _gravando("paused_state_save_failed", paused=paused) as gravacao:
        flag = config_dir(ensure=True) / _PAUSED_FLAG_FILE
        if paused:
            escrever_inteiro(flag, "1\n")
        else:
            flag.unlink(missing_ok=True)
        logger.debug("paused_state_saved", paused=paused)
    return gravacao.gravou


def load_paused_state() -> bool:
    """Retorna True se o daemon foi deixado pausado na sessão anterior."""
    try:
        return (config_dir() / _PAUSED_FLAG_FILE).exists()
    except Exception:
        return False


_FREESTYLE_LIGADO_FLAG_FILE = "freestyle_ligado.flag"
_FLAG_DO_CADEADO_ANTIGO = "autoswitch_locked.flag"


def save_freestyle_ligado(ligado: bool) -> bool:
    """Persiste o Modo Freestyle (O-FREESTYLE-E-UMA-CAMADA-SO-01). ``False``: não gravou."""
    with _gravando("freestyle_ligado_nao_salvou", ligado=ligado) as gravacao:
        flag = config_dir(ensure=True) / _FREESTYLE_LIGADO_FLAG_FILE
        if ligado:
            escrever_inteiro(flag, "1\n")
        else:
            flag.unlink(missing_ok=True)
        logger.debug("freestyle_ligado_salvo", ligado=ligado)
    return gravacao.gravou


def _o_cadeado_antigo_vira_freestyle(base: Path) -> None:
    """One-shot: o `autoswitch_locked.flag` LIGADO vira `freestyle_ligado.flag`."""
    antigo = base / _FLAG_DO_CADEADO_ANTIGO
    if not antigo.exists():
        return
    novo = base / _FREESTYLE_LIGADO_FLAG_FILE
    if not novo.exists():
        escrever_inteiro(novo, "1\n")
    antigo.unlink(missing_ok=True)
    logger.info("cadeado_antigo_virou_freestyle_ligado")


def load_freestyle_ligado() -> bool:
    """True se o Modo Freestyle foi deixado ligado na sessão anterior."""
    try:
        base = config_dir()
        with contextlib.suppress(OSError):
            _o_cadeado_antigo_vira_freestyle(base)
        return (base / _FREESTYLE_LIGADO_FLAG_FILE).exists()
    except Exception:
        return False


_NATIVE_MODE_FLAG_FILE = "native_mode.flag"


def save_native_mode(active: bool, *, emu_stash: dict[str, Any] | None = None) -> bool:
    """Persiste o Modo Nativo (FEAT-NATIVE-MODE-01) — existe = ativo. ``False`` = não gravou."""
    with _gravando("native_mode_save_failed", active=active) as gravacao:
        _escrever_a_bandeira(
            _NATIVE_MODE_FLAG_FILE, json.dumps(emu_stash or {}) if active else None)
        logger.debug("native_mode_saved", active=active)
    return gravacao.gravou


def load_native_mode() -> tuple[bool, dict[str, Any]]:
    """Retorna (ativo, emu_stash) da sessão anterior."""
    try:
        path = config_dir() / _NATIVE_MODE_FLAG_FILE
        if not path.exists():
            return False, {}
        raw = path.read_text(encoding="utf-8").strip()
        try:
            stash = json.loads(raw) if raw else {}
            if not isinstance(stash, dict):
                stash = {}
        except (json.JSONDecodeError, ValueError):
            stash = {}
        return True, stash
    except Exception:
        return False, {}


_MOUSE_EMULATION_FLAG_FILE = "mouse_emulation.flag"


def _read_mouse_flag() -> dict[str, Any] | None:
    """Lê o flag de mouse cru: ``None`` = arquivo ausente (nunca configurada)."""
    try:
        texto = _ler_a_bandeira(_MOUSE_EMULATION_FLAG_FILE)
    except Exception:
        return None
    if texto is None:
        return None
    content = texto.strip()
    if not content:
        return {}
    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        return {}
    if not isinstance(data, dict):
        return {}
    out: dict[str, Any] = {}
    raw_enabled = data.get("enabled")
    if isinstance(raw_enabled, bool):
        out["enabled"] = raw_enabled
    for key in ("speed", "scroll_speed"):
        raw = data.get(key)
        if isinstance(raw, int) and not isinstance(raw, bool):
            out[key] = raw
    return out


def save_mouse_emulation(
    enabled: bool,
    speed: int | None = None,
    scroll_speed: int | None = None,
) -> bool:
    """Persiste a PREFERÊNCIA de emulação de mouse: toggle + velocidades. ``False`` = não gravou."""
    with _gravando("mouse_emulation_state_save_failed", enabled=enabled) as gravacao:
        anterior = _read_mouse_flag() or {}
        payload: dict[str, Any] = {"enabled": bool(enabled)}
        for key, valor in (("speed", speed), ("scroll_speed", scroll_speed)):
            if valor is not None:
                payload[key] = int(valor)
            elif key in anterior:
                payload[key] = anterior[key]
        _escrever_a_bandeira(_MOUSE_EMULATION_FLAG_FILE, json.dumps(payload) + "\n")
        logger.debug(
            "mouse_emulation_state_saved",
            enabled=enabled,
            speed=payload.get("speed"),
            scroll_speed=payload.get("scroll_speed"),
        )
    return gravacao.gravou


def load_mouse_preference() -> tuple[bool | None, int | None, int | None]:
    """Preferência de mouse persistida: ``(ligada|None, speed, scroll_speed)``."""
    data = _read_mouse_flag()
    if data is None:
        return None, None, None
    return bool(data.get("enabled", True)), data.get("speed"), data.get("scroll_speed")


def load_mouse_emulation() -> tuple[bool, int | None, int | None]:
    """Retorna ``(ligada, speed, scroll_speed)`` da sessão anterior."""
    enabled, speed, scroll_speed = load_mouse_preference()
    return bool(enabled), speed, scroll_speed


_KEYBOARD_EMULATION_FLAG_FILE = "keyboard_emulation.flag"


def save_keyboard_emulation(enabled: bool) -> bool:
    """Persiste a PREFERÊNCIA de emulação de teclado (EMULACAO-NO-JOGO-01).

    Molde exato do `save_mouse_emulation` (HARM-06): JSON com a chave
    ``enabled``, gravado nos DOIS sentidos — o "off" é uma decisão de produto e tem de
    ficar escrito, não apagado. Até esta sprint o teclado emulado não tinha
    lugar nenhum onde ser desligado: o default `True` de
    `DaemonConfig.keyboard_emulation_enabled` vencia sempre, e o R1 (Alt+Tab no
    mapa default) trocava de aplicativo dentro do jogo do usuário.

    Não usa `session.json`: `save_last_profile` reescreve aquele arquivo inteiro.
    Nunca propaga exceção (o IPC/boot não pode cair por I/O): ``False`` = não gravou.
    """
    with _gravando("keyboard_emulation_state_save_failed", enabled=enabled) as gravacao:
        flag = config_dir(ensure=True) / _KEYBOARD_EMULATION_FLAG_FILE
        escrever_inteiro(flag, json.dumps({"enabled": bool(enabled)}) + "\n")
        logger.debug("keyboard_emulation_state_saved", enabled=enabled)
    return gravacao.gravou


def load_keyboard_preference() -> bool | None:
    """Preferência persistida do teclado emulado: ``True``/``False``/``None``.

    ``None`` = **nunca configurada** (arquivo ausente, que é o caso de toda
    instalação anterior a esta sprint). Quem lê no boot mantém, nesse caso, o
    default histórico da config (`DaemonConfig.keyboard_emulation_enabled`,
    hoje `True`) — ver a precedência em `daemon/lifecycle.py:914-917`.

    Tolerante a conteúdo legado/malformado do mesmo jeito que
    `_read_mouse_flag`: arquivo vazio ou JSON inválido conta como "ligada" (era
    o que existir-o-arquivo queria dizer), tipo errado em ``enabled`` também.
    Erro de I/O vira ``None`` (nunca decidiu) — fail-safe é não mudar nada.
    """
    try:
        flag = config_dir() / _KEYBOARD_EMULATION_FLAG_FILE
        if not flag.exists():
            return None
        content = flag.read_text(encoding="utf-8").strip()
    except Exception:
        return None
    if not content:
        return True
    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        return True
    if not isinstance(data, dict):
        return True
    raw = data.get("enabled")
    if isinstance(raw, bool):
        return raw
    return True


_NAVEGACAO_INTERNA_FLAG_FILE = "navegacao_interna.flag"
TIPOS_DE_NAVEGACAO = ("interna", "computador")


def save_navegacao_interna(
    ligada: bool, tipo: str, *, interna: bool = True, uso_geral: bool = True
) -> bool:
    """Guarda a Navegação Interna: ``{"ligada", "tipo", "interna", "uso_geral"}``.

    ``interna`` e ``uso_geral`` são duas das três pílulas de «Permitir navegação» (a Steam é o
    ``big_picture.flag``). A Interna é da máquina e não do perfil
    (``D-2909-A-NAVEGACAO-INTERNA-E-DA-JANELA``); o I/O nunca derruba o IPC; ``False`` = não
    gravou.
    """
    with _gravando("navegacao_interna_nao_salvou", ligada=ligada) as gravacao:
        tipo_valido = tipo if tipo in TIPOS_DE_NAVEGACAO else TIPOS_DE_NAVEGACAO[0]
        flag = config_dir(ensure=True) / _NAVEGACAO_INTERNA_FLAG_FILE
        escrever_inteiro(flag, json.dumps({
            "ligada": bool(ligada), "tipo": tipo_valido,
            "interna": bool(interna), "uso_geral": bool(uso_geral)}) + "\n")
        logger.debug("navegacao_interna_salva", ligada=ligada, tipo=tipo_valido)
    return gravacao.gravou


def load_navegacao_interna() -> tuple[bool, str]:
    """``(ligada, tipo)`` guardados; sem arquivo, nasce ligada no tipo Interna.

    Nasce LIGADA (ordem de 19/10/2026: a Interna só age com a janela na
    frente, e fora da janela os botões voltam ao jogo). Caducou nesse dia o «nasce
    desligada na primeira vez» (*«possa Ligar o modo e mandar ver»*). A escolha
    gravada continua valendo; conteúdo malformado conta como nunca escolhido.
    """
    try:
        flag = config_dir() / _NAVEGACAO_INTERNA_FLAG_FILE
        if not flag.exists():
            return True, TIPOS_DE_NAVEGACAO[0]
        data = json.loads(flag.read_text(encoding="utf-8").strip() or "{}")
    except Exception:
        return True, TIPOS_DE_NAVEGACAO[0]
    if not isinstance(data, dict):
        return True, TIPOS_DE_NAVEGACAO[0]
    tipo = data.get("tipo")
    return (
        data.get("ligada") is not False,
        tipo if tipo in TIPOS_DE_NAVEGACAO else TIPOS_DE_NAVEGACAO[0],
    )


def load_permitidas() -> tuple[bool, bool, bool]:
    """``(interna, uso_geral, guardadas)``: as duas pílulas de «Permitir navegação» que moram aqui.

    Sem as duas chaves, a escolha de antes de 01/12/2026 migra: a pílula da escolha antiga acesa e
    as outras apagadas (o Big Picture ligado era a Steam; senão, o ``tipo`` guardado). Sem
    escolha nenhuma, a de fábrica: as duas acesas. ``guardadas`` falso diz que há migração a
    gravar: quem carrega a grava uma vez, para a Steam desligada depois não migrar de novo para
    outra pílula.
    """
    try:
        flag = config_dir() / _NAVEGACAO_INTERNA_FLAG_FILE
        data = (json.loads(flag.read_text(encoding="utf-8").strip() or "{}")
                if flag.exists() else None)
    except Exception:
        data = None
    if isinstance(data, dict) and isinstance(data.get("interna"), bool) and isinstance(
            data.get("uso_geral"), bool):
        return data["interna"], data["uso_geral"], True
    if load_big_picture():
        return False, False, False
    if not isinstance(data, dict) or data.get("tipo") not in TIPOS_DE_NAVEGACAO:
        return True, True, data is None
    tipo = data["tipo"]
    return tipo == TIPOS_DE_NAVEGACAO[0], tipo == TIPOS_DE_NAVEGACAO[1], False


_BIG_PICTURE_FLAG_FILE = "big_picture.flag"
NA_STEAM_BIG_PICTURE = "big-picture"
NA_STEAM_PADRAO = "padrao"  # (noqa-acento)
NA_STEAM_ACEITOS = (NA_STEAM_BIG_PICTURE, NA_STEAM_PADRAO)


def save_big_picture(ligado: bool, na_steam: str = NA_STEAM_BIG_PICTURE) -> bool:
    """Guarda o «Modo Big Picture» e o que a Steam navega: ``{"ligado", "na_steam"}``.

    A-ABA-NAVEGACAO-FAZ-O-QUE-DIZ-E-O-MODO-STEAM-NAVEGA-O-BIG-PICTURE-01. É da
    máquina e não do perfil, como a Navegação Interna: trocar de perfil não o
    desliga. O I/O nunca derruba o IPC; ``False`` = não gravou.
    """
    with _gravando("big_picture_nao_salvou", ligado=ligado) as gravacao:
        flag = config_dir(ensure=True) / _BIG_PICTURE_FLAG_FILE
        escrever_inteiro(
            flag, json.dumps({"ligado": bool(ligado), "na_steam": na_steam}) + "\n")
        logger.debug("big_picture_salvo", ligado=ligado)
    return gravacao.gravou


def load_big_picture() -> bool:
    """O que foi guardado; sem arquivo, ou malformado, nasce desligado."""
    try:
        flag = config_dir() / _BIG_PICTURE_FLAG_FILE
        if not flag.exists():
            return False
        data = json.loads(flag.read_text(encoding="utf-8").strip() or "{}")
    except Exception:
        return False
    return isinstance(data, dict) and data.get("ligado") is True


def load_na_steam() -> str:
    """O que a Steam navega, guardado; sem arquivo, sem o campo ou malformado, o Big Picture."""
    try:
        flag = config_dir() / _BIG_PICTURE_FLAG_FILE
        if not flag.exists():
            return NA_STEAM_BIG_PICTURE
        data = json.loads(flag.read_text(encoding="utf-8").strip() or "{}")
    except Exception:
        return NA_STEAM_BIG_PICTURE
    guardado = data.get("na_steam") if isinstance(data, dict) else None
    return guardado if guardado in NA_STEAM_ACEITOS else NA_STEAM_BIG_PICTURE


_PLUGINS_FLAG_FILE = "plugins.flag"


def save_plugins_enabled(enabled: bool) -> bool:
    """Grava a escolha de ligar os plugins (``hefesto plugin ligar|desligar``).

    Plugin de terceiro roda com os privilégios do daemon: ligado só pela mão
    de quem o instalou, e desligado é o padrão (OS-INTERRUPTORES-QUE-NINGUEM-LIGA-01,
    02/10/2026). Vale na próxima subida do daemon. ``False`` = não gravou.
    """
    with _gravando("plugins_flag_save_failed", enabled=enabled) as gravacao:
        flag = config_dir(ensure=True) / _PLUGINS_FLAG_FILE
        escrever_inteiro(flag, json.dumps({"enabled": bool(enabled)}) + "\n")
    return gravacao.gravou


def load_plugins_enabled() -> bool:
    """A escolha gravada por :func:`save_plugins_enabled`; sem arquivo, desligado."""
    try:
        flag = config_dir() / _PLUGINS_FLAG_FILE
        if not flag.exists():
            return False
        data = json.loads(flag.read_text(encoding="utf-8") or "{}")
    except Exception:
        return False
    return isinstance(data, dict) and data.get("enabled") is True


_METRICS_FLAG_FILE = "metrics.flag"


def save_metrics_enabled(enabled: bool) -> bool:
    """Grava a escolha de expor as métricas (``hefesto metrics ligar|desligar``).

    Ferramenta de diagnóstico, desligada por padrão: só a mão de quem quer
    medir a liga (OS-INTERRUPTORES-QUE-NINGUEM-LIGA-01, 03/10/2026). Vale na
    próxima subida do daemon. ``False`` = não gravou.
    """
    with _gravando("metrics_flag_save_failed", enabled=enabled) as gravacao:
        flag = config_dir(ensure=True) / _METRICS_FLAG_FILE
        escrever_inteiro(flag, json.dumps({"enabled": bool(enabled)}) + "\n")
    return gravacao.gravou


def load_metrics_enabled() -> bool:
    """A escolha gravada por :func:`save_metrics_enabled`; sem arquivo, desligada."""
    try:
        flag = config_dir() / _METRICS_FLAG_FILE
        if not flag.exists():
            return False
        data = json.loads(flag.read_text(encoding="utf-8") or "{}")
    except Exception:
        return False
    return isinstance(data, dict) and data.get("enabled") is True


_GAMEPAD_EMULATION_FLAG_FILE = "gamepad_emulation.flag"

_GAMEPAD_DISABLED_FLAG_FILE = "gamepad_disabled.flag"


def save_gamepad_emulation(enabled: bool, flavor: str | None = None) -> bool:
    """Persiste o estado do gamepad virtual (FEAT-DSX-GAMEPAD-FLAVOR-01). ``False`` = não gravou."""
    with _gravando("gamepad_emulation_state_save_failed", enabled=enabled) as gravacao:
        if enabled:
            _escrever_a_bandeira(
                _GAMEPAD_EMULATION_FLAG_FILE, f"{(flavor or 'dualsense').strip()}\n")
            _escrever_a_bandeira(_GAMEPAD_DISABLED_FLAG_FILE, None)
        else:
            _escrever_a_bandeira(_GAMEPAD_EMULATION_FLAG_FILE, None)
            _escrever_a_bandeira(_GAMEPAD_DISABLED_FLAG_FILE, "1\n")
        logger.debug("gamepad_emulation_state_saved", enabled=enabled, flavor=flavor)
    return gravacao.gravou


def load_gamepad_preference() -> tuple[bool | None, str | None]:
    """Preferência PERSISTIDA do gamepad virtual: ``(ligado|None, flavor)``."""
    try:
        texto = _ler_a_bandeira(_GAMEPAD_EMULATION_FLAG_FILE)
        if texto is not None:
            return True, (texto.strip() or None)
        if _ler_a_bandeira(_GAMEPAD_DISABLED_FLAG_FILE) is not None:
            return False, None
        return None, None
    except Exception:
        return None, None


_GAMEPAD_CAMINHO_FLAG_FILE = "gamepad_caminho.flag"

ORIGEM_DO_GESTO_FORA_DO_JOGO = "gesto_fora_do_jogo"
ORIGEM_DA_MIGRACAO_UNICA = "migracao_unica"


def save_gamepad_caminho(caminho: str | None, *, origem: str | None = None) -> bool:
    """Persiste o caminho escolhido, com a origem e a hora; vazio apaga. ``False`` = não gravou."""
    with _gravando("gamepad_caminho_save_failed", origem=origem) as gravacao:
        alvo = config_dir(ensure=True) / _GAMEPAD_CAMINHO_FLAG_FILE
        if caminho and caminho.strip():
            from datetime import datetime

            dado = {
                "caminho": caminho.strip(),
                "origem": origem,
                "quando": datetime.now().astimezone().isoformat(timespec="seconds"),
            }
            escrever_inteiro(alvo, json.dumps(dado, ensure_ascii=False) + "\n")
        else:
            alvo.unlink(missing_ok=True)
        logger.debug("gamepad_caminho_salvo", caminho=caminho, origem=origem)
    return gravacao.gravou


def load_gamepad_caminho_com_origem() -> tuple[str | None, str | None]:
    """``(caminho, origem)`` gravados, crus. O arquivo antigo tem origem ``None``."""
    try:
        alvo = config_dir() / _GAMEPAD_CAMINHO_FLAG_FILE
        if not alvo.exists():
            return None, None
        texto = alvo.read_text(encoding="utf-8").strip()
    except Exception:
        return None, None
    if not texto:
        return None, None
    if texto.startswith("{"):
        try:
            dado = json.loads(texto)
        except ValueError:
            return None, None
        if not isinstance(dado, dict):
            return None, None
        caminho = dado.get("caminho")
        origem = dado.get("origem")
        return (
            caminho if isinstance(caminho, str) and caminho else None,
            origem if isinstance(origem, str) and origem else None,
        )
    return texto, None


def load_gamepad_emulation() -> tuple[bool, str | None]:
    """Retorna (ligado, flavor) do gamepad virtual da sessão anterior."""
    enabled, flavor = load_gamepad_preference()
    return bool(enabled), flavor


_COOP_DISABLED_FLAG_FILE = "coop_disabled.flag"
_COOP_ENABLED_FLAG_FILE_LEGACY = "coop_enabled.flag"


def save_coop_enabled(enabled: bool) -> bool:
    """Faxina dos flags de co-op — NUNCA grava opt-out (lápide). ``False``: não gravou."""
    with _gravando("coop_enabled_state_save_failed", pedido=bool(enabled)) as gravacao:
        cfg = config_dir(ensure=True)
        (cfg / _COOP_ENABLED_FLAG_FILE_LEGACY).unlink(missing_ok=True)
        (cfg / _COOP_DISABLED_FLAG_FILE).unlink(missing_ok=True)
        logger.debug("coop_enabled_state_saved", enabled=True, pedido=bool(enabled))
    return gravacao.gravou


_COOP_OPTOUT_MIGRATION_MARKER = ".coop_optout_migrated"


MARCA_DO_CAMINHO_DEVOLVIDO = ".caminho_xbox_do_vazamento_devolvido"
MARCA_DA_MASCARA_DEVOLVIDA = ".mascara_xbox_do_vazamento_devolvida"


def migracao_ainda_nao_feita(marca: str) -> bool:
    """True só na primeira chamada: grava a marca e deixa a migração rodar."""
    try:
        alvo = config_dir(ensure=True) / marca
        if alvo.exists():
            return False
        escrever_inteiro(alvo, "1\n")
        return True
    except Exception as exc:
        logger.debug("migracao_marca_falhou", marca=marca, err=str(exc))
        return False


def migrate_coop_optout() -> bool:
    """One-shot: apaga o `coop_disabled.flag` das versões antigas. True = migrou."""
    try:
        cfg = config_dir(ensure=True)
        marker = cfg / _COOP_OPTOUT_MIGRATION_MARKER
        if marker.exists():
            return False
        flag = cfg / _COOP_DISABLED_FLAG_FILE
        migrou = flag.exists()
        flag.unlink(missing_ok=True)
        escrever_inteiro(marker, "1\n")
        if migrou:
            logger.info("coop_optout_migrado", motivo="o checkbox saiu da UI (LEIGO-01)")
        return migrou
    except Exception as exc:
        logger.debug("coop_optout_migracao_falhou", err=str(exc))
        return False


_ZEROS_DOS_SENSORES_FILE = "zeros-dos-sensores.json"


def ler_os_zeros() -> dict[str, Any]:
    """Os zeros guardados, como o arquivo os tem; vazio sem arquivo ou com arquivo torto."""
    try:
        dados = json.loads((config_dir() / _ZEROS_DOS_SENSORES_FILE).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError, UnicodeDecodeError):
        return {}
    except Exception as exc:
        logger.debug("zeros_load_failed", err=str(exc))
        return {}
    return dados if isinstance(dados, dict) else {}


def gravar_os_zeros(dados: dict[str, Any]) -> bool:
    """Grava os zeros por troca atômica. True = gravou."""
    try:
        path = config_dir(ensure=True) / _ZEROS_DOS_SENSORES_FILE
        texto = json.dumps(dados, ensure_ascii=False, indent=1, sort_keys=True)
        escrever_inteiro(path, texto)
        return True
    except Exception as exc:
        logger.warning("zeros_save_failed", err=str(exc))
        return False


ARRANJO_NAVEGACAO = "navegacao"
ARRANJO_POINT_AND_CLICK = "point_and_click"
ARRANJOS_DO_DESKTOP = (ARRANJO_NAVEGACAO, ARRANJO_POINT_AND_CLICK)
_ARRANJO_DO_DESKTOP_FILE = "arranjo_do_desktop.json"
_PREF_ANTIGA_DA_NAVEGACAO = "jogar_navegacao_no_desligado"


def save_arranjo_do_desktop(arranjo: str) -> bool:
    """Guarda o arranjo do `desktop` (``{"arranjo": ...}``); valor fora da lista não grava e diz
    ``False``."""
    if arranjo not in ARRANJOS_DO_DESKTOP:
        return False
    with _gravando("arranjo_do_desktop_nao_salvou", arranjo=arranjo) as gravacao:
        flag = config_dir(ensure=True) / _ARRANJO_DO_DESKTOP_FILE
        escrever_inteiro(flag, json.dumps({"arranjo": arranjo}) + "\n")
    return gravacao.gravou


def load_arranjo_do_desktop() -> str:
    """O arranjo guardado; sem ele, o último clique da janela; sem os dois, o Point and click."""
    try:
        flag = config_dir() / _ARRANJO_DO_DESKTOP_FILE
        if flag.exists():
            data = json.loads(flag.read_text(encoding="utf-8").strip() or "{}")
            if isinstance(data, dict) and data.get("arranjo") in ARRANJOS_DO_DESKTOP:
                return str(data["arranjo"])
        from hefesto_dualsense4unix.app.gui_prefs import load_gui_prefs

        if load_gui_prefs().get(_PREF_ANTIGA_DA_NAVEGACAO) is True:
            return ARRANJO_NAVEGACAO
    except Exception as exc:
        logger.debug("arranjo_do_desktop_nao_leu", err=str(exc))
    return ARRANJO_POINT_AND_CLICK


__all__ = [
    "ARRANJOS_DO_DESKTOP",
    "ARRANJO_NAVEGACAO",
    "ARRANJO_POINT_AND_CLICK",
    "a_escolha_do_usuario",
    "contando_as_falhas_de_gravacao",
    "encerrar_o_reinicio",
    "espelhar_a_escolha",
    "esquecer_a_escolha",
    "gravar_a_escolha",
    "gravar_os_zeros",
    "ler_os_zeros",
    "load_arranjo_do_desktop",
    "load_freestyle_ligado",
    "load_gamepad_caminho_com_origem",
    "load_gamepad_emulation",
    "load_gamepad_preference",
    "load_keyboard_preference",
    "load_last_profile",
    "load_metrics_enabled",
    "load_mouse_emulation",
    "load_mouse_preference",
    "load_paused_state",
    "load_plugins_enabled",
    "marcar_o_reinicio",
    "marcar_que_o_servico_subiu",
    "migrar_a_escolha_do_usuario",
    "o_jogo_em_cena_no_disco",
    "o_nome_que_o_boot_restaura",
    "o_nome_que_vale_sem_o_servico",
    "read_active_marker",
    "reinicio_em_curso",
    "reinicio_subiu",
    "resolve_boot_profile",
    "save_active_marker",
    "save_arranjo_do_desktop",
    "save_coop_enabled",
    "save_freestyle_ligado",
    "save_gamepad_caminho",
    "save_gamepad_emulation",
    "save_keyboard_emulation",
    "save_last_profile",
    "save_metrics_enabled",
    "save_mouse_emulation",
    "save_paused_state",
    "save_plugins_enabled",
]
