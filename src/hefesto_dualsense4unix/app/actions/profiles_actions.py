from __future__ import annotations

import contextlib
from typing import Any, NamedTuple

from hefesto_dualsense4unix.app.actions.carona_do_wrapper import (
    CaronaDoWrapperMixin,
)
from hefesto_dualsense4unix.profiles import schema as _schema
from hefesto_dualsense4unix.profiles.schema import (
    Match,
    Profile,
)
from hefesto_dualsense4unix.profiles.simple_match import ROTULO_SO_QUANDO_ESCOLHER
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)


PRIORIDADE_MAXIMA = _schema.PRIORIDADE_MAXIMA

_FOLGA_ACIMA_DO_CATCH_ALL = 10


LABEL_SO_MANUAL = ROTULO_SO_QUANDO_ESCOLHER

_MATCH_LABELS: dict[str, str] = {
    "any": LABEL_SO_MANUAL,
    "criteria": "Só neste programa",
    "manual": LABEL_SO_MANUAL,
}


def _match_label(match: object) -> str:
    tipo = getattr(match, "type", None)
    if tipo == "criteria" and not (
        getattr(match, "window_class", None)
        or getattr(match, "window_title_regex", None)
        or getattr(match, "process_name", None)
    ):
        return LABEL_SO_MANUAL
    if tipo is not None:
        return _MATCH_LABELS.get(str(tipo), str(tipo))
    return _MATCH_LABELS.get(str(match), str(match))


def rotulo_quando_usar(
    profile: Any, perfis: list[Any], incumbente: str | None = None
) -> str:
    del perfis, incumbente
    return _match_label(getattr(profile, "match", None))


def explicacao_da_disputa(
    profile: Any, perfis: list[Any], incumbente: str | None = None
) -> str:
    del profile, perfis, incumbente
    return ""


def perfil_que_o_usuario_ativou() -> str | None:
    from hefesto_dualsense4unix.utils.session import o_nome_que_vale_sem_o_servico

    with contextlib.suppress(Exception):
        return o_nome_que_vale_sem_o_servico()
    return None


ROTULO_NAO_SEI = "—"

ROTULO_NENHUM = "Nenhum"


class PerfilQueVale(NamedTuple):
    nome: str | None
    fonte: str

    @property
    def sabe(self) -> bool:
        return self.fonte != "nao_sei"

    @property
    def rotulo(self) -> str:
        if self.nome:
            return self.nome
        return ROTULO_NENHUM if self.fonte == "nenhum" else ROTULO_NAO_SEI


def perfil_que_esta_valendo(state: Any = None) -> PerfilQueVale:
    houve_resposta = isinstance(state, dict)
    if houve_resposta:
        do_daemon = state.get("active_profile")
        if isinstance(do_daemon, str) and do_daemon:
            return PerfilQueVale(do_daemon, "daemon")
    do_disco: str | None = None
    with contextlib.suppress(Exception):
        do_disco = perfil_que_o_usuario_ativou()
    if do_disco:
        return PerfilQueVale(do_disco, "disco")
    return PerfilQueVale(None, "nenhum" if houve_resposta else "nao_sei")


_AVISO_DA_REMOCAO_DO_ATIVO = (
    "Este é o perfil que está valendo agora.\n"
    "Remover o arquivo não desfaz o que já está no controle: a cor, os "
    "gatilhos e a vibração dele seguem aplicados até você ativar outro perfil.\n"
    "E o marcador em disco vai apontar para um perfil que não existe mais — "
    "ative outro perfil em seguida para acertar os dois."
)


def frase_da_remocao_do_perfil_ativo(nome: str, valendo: Any) -> str | None:
    if not nome:
        return None
    do_dono = getattr(valendo, "nome", None)
    fonte = getattr(valendo, "fonte", "nao_sei")
    if not isinstance(do_dono, str) or not do_dono or fonte == "nao_sei":
        return None
    from hefesto_dualsense4unix.profiles.slug import slugify

    if slugify(do_dono) != slugify(nome):
        return None
    return _AVISO_DA_REMOCAO_DO_ATIVO


def ordem_de_exibicao(perfis: list[Any], ativo: str | None) -> list[Any]:
    if not ativo:
        return list(perfis)
    primeiro = [p for p in perfis if str(getattr(p, "name", "")) == ativo]
    resto = [p for p in perfis if str(getattr(p, "name", "")) != ativo]
    return primeiro + resto


_NOMES_DAS_SECOES_DA_ATIVACAO: dict[str, str] = {
    "mode": "modo",
    "suppression": "modo jogo",
    "rumble_policy": "vibração",
    "speaker": "alto-falante",
    "trigger": "gatilhos",
    "led": "luzes",
    "rumble_passthrough": "vibração do jogo",
    "button_actions": "o que cada botão faz",
    "remapeamento": "a troca de botões",
    "movimento": "a mira",
    "mic:ganho": "ganho do microfone",
}

_PECAS_POR_CONTROLE: tuple[tuple[str, str], ...] = (
    ("mic:ganho:", "ganho do microfone de um controle"),
    ("mic:", "microfone de um controle"),
    ("speaker:", "alto-falante de um controle"),
    ("mascara:", "modo de um controle"),
    ("sensores:", "sensores de um controle"),
    ("movimento:", "mira de um controle"),
)

_PECAS_CUJO_VALOR_E_O_DADO: dict[str, frozenset[str]] = {
    "mascara:": frozenset({"recusado"}),
    "sensores:": frozenset(),
}

_PECAS_QUE_ESPERAM_O_CONTROLE = ("speaker:", "mic:")
_SEM_CONTROLE = "ignorado_sem_controle"


def nome_da_secao_da_ativacao(chave: str) -> str:
    if chave in _NOMES_DAS_SECOES_DA_ATIVACAO:
        return _NOMES_DAS_SECOES_DA_ATIVACAO[chave]
    for prefixo, nome in _PECAS_POR_CONTROLE:
        if chave.startswith(prefixo):
            uniq = chave[len(prefixo) :]
            return f"{nome} ({uniq})" if uniq else nome
    return _NOMES_DAS_SECOES_DA_ATIVACAO.get(chave, chave)


def _e_falta(chave: str, estado: str) -> bool:
    for prefixo, so_estas in _PECAS_CUJO_VALOR_E_O_DADO.items():
        if chave.startswith(prefixo):
            return estado in so_estas
    if estado in NAO_E_FALTA:
        return False
    if estado == _SEM_CONTROLE and chave.startswith(_PECAS_QUE_ESPERAM_O_CONTROLE):
        return False
    return estado != "aplicado"


NAO_E_FALTA = frozenset(
    {"de_fabrica", "do_computador", "desligado", "ignorado_sem_device", "pedido"}
)


def relato_da_ativacao(result: Any) -> dict[str, Any] | None:
    if not isinstance(result, dict):
        return None
    secoes = result.get("secoes")
    if not isinstance(secoes, dict) or not secoes:
        return None
    aplicadas = [
        str(s)
        for s, estado in secoes.items()
        if str(estado) == "aplicado"
        or (
            str(s).startswith(tuple(_PECAS_CUJO_VALOR_E_O_DADO))
            and not _e_falta(str(s), str(estado))
        )
    ]
    nao_entraram = {
        nome_da_secao_da_ativacao(str(s)): str(estado)
        for s, estado in secoes.items()
        if _e_falta(str(s), str(estado))
    }
    return {"applied": aplicadas, "failed": nao_entraram}


def mensagem_de_ativacao(name: str, result: Any = None) -> str:
    relato = relato_da_ativacao(result)
    if relato is None or not relato["failed"]:
        return f"Perfil ativado: {name}"
    from hefesto_dualsense4unix.app.actions.footer_actions import (
        _mensagem_de_aplicacao,
    )

    return f"Perfil ativado: {name} — {_mensagem_de_aplicacao(relato)}"


def mensagem_do_salvar(
    name: str,
    renomeado_de: str | None = None,
    reaplicou: bool = False,
    result: Any = None,
) -> str:
    cabeca = (
        f"Perfil renomeado: {renomeado_de} → {name}"
        if renomeado_de is not None
        else f"Perfil salvo: {name}"
    )
    if not reaplicou:
        return cabeca
    relato = relato_da_ativacao(result)
    if relato is None or not relato["failed"]:
        if renomeado_de is not None:
            return f"{cabeca} (reaplicado no controle)"
        return f"Perfil salvo e reaplicado no controle: {name}"
    from hefesto_dualsense4unix.app.actions.footer_actions import (
        _mensagem_de_aplicacao,
    )

    return f"{cabeca} — {_mensagem_de_aplicacao(relato)}"


class ProfilesActionsMixin(CaronaDoWrapperMixin):
    _profiles_store: Any
    _mode_advanced: bool = False
    _profiles_cache: list[Profile]
    _suppress_advanced_toggle: bool = False
    _duplicate_source: Profile | None = None
    _aplica_a: Any
    _mode_kind_selector: Any = None
    _mode_flavor_selector: Any = None
    _mode_flavor_price_label: Any = None
    _mode_gamepad_opts: Any = None
    _regra_do_disco: Match | None = None
    _assinatura_da_regra_ao_abrir: tuple[object, ...] | None = None
    _prioridade_do_disco: int | None = None
    _prioridade_ao_abrir: int | None = None
    _regra_tocada: bool = False
    _prioridade_tocada: bool = False
    _modo_tocado: bool = False
    _selecao_programatica: bool = False
    _alvo_do_salvar: str | None = None
    _active_profile_hint: str | None = None


    SEM_NOME_NO_DISCO = "nome não encontrado"

    def _nome_do_appid(self, appid: str) -> str | None:
        mapa = getattr(self, "_nomes_dos_jogos", None)
        if not isinstance(mapa, dict):
            return None
        nome = mapa.get(appid)
        return nome if isinstance(nome, str) and nome.strip() else None


    def _prioridade_acima_dos_catch_all(self) -> int:
        cache: list[Profile] = getattr(self, "_profiles_cache", None) or []
        tetos = [p.priority for p in cache if p.e_catch_all]
        base = max(tetos) if tetos else 0
        return max(0, min(PRIORIDADE_MAXIMA, base + _FOLGA_ACIMA_DO_CATCH_ALL))
