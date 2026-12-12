from __future__ import annotations

import contextlib
from dataclasses import dataclass
from typing import Any

from hefesto_dualsense4unix.core.rumble import SEM_TETO, teto_do_orcamento
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

TITULO = "Desempenho"

DICA: str | None = (
    "O que fica ligado em todos os controles, e quanto do rádio isso ocupa. As "
    "abas continuam mandando no que fazem — nenhum ajuste seu é apagado."
)

def _lista(itens: list[str]) -> str:
    if len(itens) <= 1:
        return "".join(itens)
    return f"{', '.join(itens[:-1])} e {itens[-1]}"


PERFIL_TUDO_LIGADO = "tudo_ligado"
PERFIL_BATERIA_LONGA = "bateria_longa"
PERFIL_EU_ESCOLHO = "eu_escolho"

PERFIS: tuple[str, ...] = (
    PERFIL_TUDO_LIGADO,
    PERFIL_BATERIA_LONGA,
    PERFIL_EU_ESCOLHO,
)

ROTULOS_DOS_PERFIS: dict[str, str] = {
    PERFIL_TUDO_LIGADO: "Perfil máximo",
    PERFIL_BATERIA_LONGA: "Perfil econômico",
    PERFIL_EU_ESCOLHO: "Personalizado",
}

TETO_POR_PERFIL: dict[str, str | None] = {
    PERFIL_TUDO_LIGADO: "balanceado",
    PERFIL_BATERIA_LONGA: "economia",
    PERFIL_EU_ESCOLHO: None,
}

PERFIL_POR_TETO: dict[str, str] = {
    "economia": PERFIL_BATERIA_LONGA,
    "balanceado": PERFIL_TUDO_LIGADO,
    "max": PERFIL_TUDO_LIGADO,
    "auto": PERFIL_TUDO_LIGADO,
}


@dataclass(frozen=True)
class LinhaDoTeto:
    nome: str
    vem_de: str
    ponto_de_aplicacao: str | None = None

    @property
    def tem_ponto(self) -> bool:
        return bool(self.ponto_de_aplicacao)


LINHAS_DO_TETO: tuple[LinhaDoTeto, ...] = (
    LinhaDoTeto(
        "Vibração",
        "Rumble",
        "hefesto_dualsense4unix.core.rumble:_effective_mult",
    ),
    LinhaDoTeto(
        "Gatilhos",
        "Gatilhos",
        "hefesto_dualsense4unix.profiles.manager:_perfil_na_economia",
    ),
    LinhaDoTeto(
        "Barra de luz",
        "Lightbar",
        "hefesto_dualsense4unix.profiles.manager:_perfil_na_economia",
    ),
    LinhaDoTeto("Microfone por BT", "Os controles"),
    LinhaDoTeto("Giroscópio", "Perfis"),
)

def _dica_da_bateria_longa() -> str:
    chave = TETO_POR_PERFIL[PERFIL_BATERIA_LONGA]
    teto = teto_do_orcamento(chave) if isinstance(chave, str) else None
    forca = f"{round(teto * 100)}% da força" if teto is not None else SEM_TETO
    frase = f"Vibração com {forca}"
    mais_fracos = [
        linha.nome.lower()
        for linha in LINHAS_DO_TETO
        if linha.tem_ponto and linha.nome != "Vibração"
    ]
    if mais_fracos:
        frase += f"; {_lista(mais_fracos)} mais fracos, sem apagar"
    pendentes = [linha.nome if i == 0 else linha.nome[0].lower() + linha.nome[1:]
                 for i, linha in enumerate(x for x in LINHAS_DO_TETO if not x.tem_ponto)]
    if not pendentes:
        return f"{frase}."
    return f"{frase}. {_lista(pendentes)} continuam como estão."


DICAS: dict[str, str] = {
    PERFIL_TUDO_LIGADO: (
        "Gatilho adaptativo, vibração no que o jogo pedir, barra de luz, "
        "giroscópio e touchpad."
    ),
    PERFIL_BATERIA_LONGA: _dica_da_bateria_longa(),
    PERFIL_EU_ESCOLHO: (
        "Nenhum teto geral: os ajustes de cada aba mandam, um por um."
    ),
}

COLUNAS: tuple[str, ...] = ("O que", "Vem de", *(ROTULOS_DOS_PERFIS[p] for p in PERFIS))


def alcance_de_hoje() -> str:
    com_ponto = [linha.nome for linha in LINHAS_DO_TETO if linha.tem_ponto]
    sem_ponto = [linha.nome for linha in LINHAS_DO_TETO if not linha.tem_ponto]
    alcanca = _lista(com_ponto) if com_ponto else "nada"
    if not sem_ponto:
        return f"Por enquanto o teto alcança {alcanca}."
    return (
        f"Por enquanto o teto alcança {alcanca} e nada mais. "
        f"{_lista(sem_ponto)} entram quando ganharem esse ponto."
    )


DICA = f"{DICA} {alcance_de_hoje()}"


def orcamento_em_vigor(host: Any = None) -> str | None:
    leitor = getattr(host, "_orcamento_lido", None) if host is not None else None
    if leitor is not None:
        with contextlib.suppress(Exception):
            valor = leitor()
            return valor if isinstance(valor, str) else None
        return None
    from hefesto_dualsense4unix.utils.maquina import carregar_maquina

    return carregar_maquina().orcamento.teto


def orcamento_na_tela(host: Any = None) -> str | None:
    pendente = getattr(host, "_maquina_pendente", None) or {}
    orcamento = pendente.get("orcamento") if isinstance(pendente, dict) else None
    if isinstance(orcamento, dict) and "teto" in orcamento:
        teto = orcamento["teto"]
        return str(teto) if isinstance(teto, str) else None
    return orcamento_em_vigor(host)


def perfil_na_tela(host: Any = None) -> str | None:
    gravado = orcamento_na_tela(host)
    if not isinstance(gravado, str):
        return None
    return PERFIL_POR_TETO.get(gravado)
