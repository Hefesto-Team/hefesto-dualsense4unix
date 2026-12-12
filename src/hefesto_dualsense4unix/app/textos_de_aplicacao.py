from __future__ import annotations

from typing import Any

from hefesto_dualsense4unix.app.alvo_de_edicao import MOTIVO_SEM_ESTADO, alvo_de_edicao
from hefesto_dualsense4unix.app.ipc_bridge import destinos_da_aplicacao

GUARDADO = "guardado"

ALVO_SEM_NOME = "esse controle"


def com_artigo(alvo: str) -> str:
    return alvo if alvo == ALVO_SEM_NOME else f"o {alvo}"


def nome_curto_do_alvo(label: str | None) -> str:
    if not isinstance(label, str) or not label.strip():
        return ALVO_SEM_NOME
    return label.split("(")[0].strip() or ALVO_SEM_NOME


class AlvoDesconhecidoNaMesaError(RuntimeError):
    ...


def alvo_fora_da_mesa(host: Any) -> str | None:
    estado = alvo_de_edicao(host)
    if estado.desconhecido:
        raise AlvoDesconhecidoNaMesaError(estado.motivo or MOTIVO_SEM_ESTADO)
    uniq = estado.uniq
    if not isinstance(uniq, str) or not uniq:
        return None
    mapa = getattr(host, "_target_uniq_by_index", None)
    if not isinstance(mapa, dict):
        return None
    conectados = {v for v in mapa.values() if isinstance(v, str) and v}
    if uniq in conectados:
        return None
    return nome_curto_do_alvo(getattr(host, "_edit_target_label", None))


def coop_manda_nas_luzes(host: Any) -> bool:
    return bool(getattr(host, "_coop_ligado", False))


def modo_nativo_manda_no_output(host: Any) -> bool:
    return bool(getattr(host, "_modo_nativo_ligado", False))


_MOTIVO_COOP = "com o co-op ligado, quem manda nas 5 luzes é ele"
_LIBERA_COOP = "o co-op sair"
_MOTIVO_NATIVO = "em Modo Nativo quem manda no controle é o jogo"
_LIBERA_NATIVO = "o Modo Nativo sair"


def guardado_ate_o_nativo_sair(assunto: str) -> str:
    return f"{assunto} — {GUARDADO}; {_MOTIVO_NATIVO}. Vale quando {_LIBERA_NATIVO}."


def guardado_ate_o_alvo_voltar(assunto: str, alvo: str) -> str:
    return f"{assunto} — {GUARDADO}, vai valer quando {com_artigo(alvo)} voltar."


def guardado_ate_o_coop_sair(assunto: str) -> str:
    return f"{assunto} — {GUARDADO}; {_MOTIVO_COOP}. Vale quando {_LIBERA_COOP}."


def _e(partes: list[str]) -> str:
    if len(partes) == 1:
        return partes[0]
    return ", ".join(partes[:-1]) + " e " + partes[-1]


def _ponto_e_virgula(partes: list[str]) -> str:
    return "; ".join(partes)


def frase_de_guardado(
    assunto: str,
    *,
    alvo_ausente: str | None,
    coop: bool = False,
    nativo: bool = False,
) -> str | None:
    motivos: list[str] = []
    liberacoes: list[str] = []
    if coop:
        motivos.append(_MOTIVO_COOP)
        liberacoes.append(_LIBERA_COOP)
    if nativo:
        motivos.append(_MOTIVO_NATIVO)
        liberacoes.append(_LIBERA_NATIVO)
    if alvo_ausente:
        motivos.append(f"{com_artigo(alvo_ausente)} não está ligado")
        liberacoes.append(f"{com_artigo(alvo_ausente)} voltar")
    if not liberacoes:
        return None
    if len(liberacoes) == 1:
        if coop:
            return guardado_ate_o_coop_sair(assunto)
        if nativo:
            return guardado_ate_o_nativo_sair(assunto)
        assert alvo_ausente is not None
        return guardado_ate_o_alvo_voltar(assunto, alvo_ausente)
    return (
        f"{assunto} — {GUARDADO}: {_ponto_e_virgula(motivos)}. "
        f"Vale quando {_e(liberacoes)}."
    )


NADA_ACONTECEU = "nenhum controle recebeu"
NADA_ACONTECEU_MESA_VAZIA = "nenhum controle recebeu — não há controle ligado"
NADA_ACONTECEU_NATIVO = f"nenhum controle recebeu — {_MOTIVO_NATIVO}"


def mesa_vazia(host: Any) -> bool:
    mapa = getattr(host, "_target_uniq_by_index", None)
    if not isinstance(mapa, dict):
        return False
    return not any(isinstance(v, str) and v for v in mapa.values())


def frase_do_desfecho(
    assunto: str,
    corpo: object,
    host: object,
    *,
    coop_aplica: bool = False,
    nativo_aplica: bool = True,
) -> str:
    nativo = nativo_aplica and modo_nativo_manda_no_output(host)
    if isinstance(corpo, dict):
        motivo = corpo.get("motivo")
        if isinstance(motivo, str) and motivo:
            if corpo.get("status") == "ok":
                return f"{assunto} — {motivo}"
            return f"{assunto} — recusado: {motivo}"
        aplicado_em, guardado_em = destinos_da_aplicacao(corpo)
        if aplicado_em:
            if len(aplicado_em) <= 1:
                return f"{assunto} aplicado"
            return f"{assunto} aplicado em {len(aplicado_em)} controles"
        if guardado_em:
            return (
                frase_de_guardado(
                    assunto,
                    alvo_ausente=alvo_fora_da_mesa(host),
                    coop=coop_aplica and coop_manda_nas_luzes(host),
                    nativo=nativo,
                )
                or f"{assunto} — {GUARDADO}"
            )
        if nativo:
            return f"{assunto} — {NADA_ACONTECEU_NATIVO}"
        if mesa_vazia(host):
            return f"{assunto} — {NADA_ACONTECEU_MESA_VAZIA}"
        return f"{assunto} — {NADA_ACONTECEU}"
    if nativo:
        return guardado_ate_o_nativo_sair(assunto)
    if coop_aplica and coop_manda_nas_luzes(host):
        return guardado_ate_o_coop_sair(assunto)
    fora = alvo_fora_da_mesa(host)
    if fora:
        return guardado_ate_o_alvo_voltar(assunto, fora)
    return f"{assunto} aplicado"


__all__ = [
    "ALVO_SEM_NOME",
    "GUARDADO",
    "NADA_ACONTECEU",
    "NADA_ACONTECEU_MESA_VAZIA",
    "NADA_ACONTECEU_NATIVO",
    "alvo_fora_da_mesa",
    "com_artigo",
    "coop_manda_nas_luzes",
    "frase_de_guardado",
    "frase_do_desfecho",
    "guardado_ate_o_alvo_voltar",
    "guardado_ate_o_coop_sair",
    "guardado_ate_o_nativo_sair",
    "mesa_vazia",
    "modo_nativo_manda_no_output",
    "nome_curto_do_alvo",
]
