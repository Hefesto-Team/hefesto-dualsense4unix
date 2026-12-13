from __future__ import annotations

from typing import Any


AUTO = "auto-clique"


def _faixa(ident: str, rotulo: str, faixa: tuple[float, float, float, float],
           **mais: Any) -> dict[str, Any]:
    lo, hi, passo, padrao = faixa
    return {"id": ident, "rotulo": rotulo, "tipo": "deslizante", "grupo": "Auto-clique",
            "minimo": lo, "maximo": hi, "passo": passo, "padrao": padrao,  # (noqa-acento)
            **mais}


PAR = [
    {"id": "acelera", "rotulo": "Acelera", "tipo": "escolha", "grupo": "Auto-clique",
     "escolhas": ["Pelo tempo", "Pela força"], "padrao": "Pelo tempo"},  # (noqa-acento)
    _faixa("cps_inicio", "Começa em", (1, 30, 1, 4), unidade="/s",
           nunca_acima_de="cps_teto", mostra_o_maximo=True),
    _faixa("cps_teto", "Chega a", (1, 30, 1, 15), unidade="/s",
           nunca_abaixo_de="cps_inicio", mostra_o_maximo=True),
    _faixa("tempo_ate_o_teto", "Leva", (0.5, 10, 0.5, 3), unidade="s"),
]


DA_JANELA = [{"id": "ligada", "rotulo": "Ligada", "tipo": "ligado",
              "padrao": True},  # (noqa-acento)
             {"id": "mao", "rotulo": "Mão", "tipo": "escolha", "grupo": "Mão",  # (noqa-acento)
              "escolhas": ["Direita", "Esquerda"], "padrao": "Direita"}]  # (noqa-acento)


ARRANJO = {"mao": "mao", "abas": ["Mão", "Auto-clique"], "chave": "ligada",  # (noqa-acento)
           "agora": ["controle", "linhas"]}
