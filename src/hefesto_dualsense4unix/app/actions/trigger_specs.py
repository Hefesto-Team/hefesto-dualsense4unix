"""Metadata dos 19 presets de trigger pra UI dinâmica.

Cada preset expõe uma lista de parâmetros nomeados. A aba Triggers usa
essa metadata pra montar sliders Gtk.Scale dinamicamente quando o
usuário troca o preset no dropdown.

A lista é baseada em `docs/protocol/trigger-modes.md` e o registro em
`hefesto_dualsense4unix.core.trigger_effects.PRESET_FACTORIES`.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TriggerParamSpec:
    """Um slider da aba Gatilhos: o kwarg da factory e como ele se mostra.

    **`help_text` saiu em 25/08/2026 (T8), e a nota é a data.** O campo existiu
    desde o nascimento deste arquivo com `""` de padrão: **73 parâmetros, 73
    vazios, zero leitores** — nenhum construtor o preenchia e nenhuma tela o
    lia. Campo morto com nome de promessa é a `A-CASA-SABE-E-O-PRODUTO-NAO-FAZ`
    em miniatura: quem chega lê "existe dica fina por parâmetro" e não existe.

    A dica que a aba passou a ter é OUTRA, e é por modo, não por parâmetro:
    `TriggerPresetSpec.description` no botão de cada um dos 19 modos
    (`triggers_actions.install_triggers_tab`). Se ela quiser dica por
    parâmetro, são 73 frases novas — texto de tela, e portanto decisão dela.

    Apagar isto não faz ninguém repetir trabalho nem pagar custo já pago: não
    havia texto guardado no campo para se perder.
    """

    name: str          # nome do kwarg na factory
    label: str         # rótulo visível
    min_value: int
    max_value: int
    default: int = 0


@dataclass(frozen=True)
class TriggerPresetSpec:
    name: str                       # chave usada em PRESET_FACTORIES
    label: str                      # rótulo visível no dropdown
    params: tuple[TriggerParamSpec, ...]
    description: str = ""


def _pos(default: int = 0) -> TriggerParamSpec:
    return TriggerParamSpec("position", "Posição", 0, 9, default)


def _start(lo: int = 0, hi: int = 9, default: int = 0) -> TriggerParamSpec:
    return TriggerParamSpec("start", "Início", lo, hi, default)


def _end(lo: int = 1, hi: int = 9, default: int = 9) -> TriggerParamSpec:
    return TriggerParamSpec("end", "Fim", lo, hi, default)


def _force(lo: int = 0, hi: int = 255, default: int = 128) -> TriggerParamSpec:
    return TriggerParamSpec("force", "Força", lo, hi, default)


def _force_0_8(default: int = 4) -> TriggerParamSpec:
    return TriggerParamSpec("force", "Força", 0, 8, default)


def _strength(default: int = 4) -> TriggerParamSpec:
    return TriggerParamSpec("strength", "Intensidade", 0, 8, default)


#: A curva padrão dos presets por posição: firmeza crescente do solto ao
#: fundo. TRIGGER-CANON-01 — antes eram dez zeros, e dez zeros é "nenhuma zona
#: ativa": o preset existia na tela e não fazia nada ao ser aplicado.
_RAMPA_PADRAO: tuple[int, ...] = (0, 1, 2, 3, 4, 5, 6, 7, 8, 8)


def _frequency(default: int = 10) -> TriggerParamSpec:
    return TriggerParamSpec("frequency", "Frequência", 0, 255, default)


# GATILHO-PALAVRA-01 (29/07/2026): dois campos, dois donos.
#
# O `name` é CONTRATO e não muda: ele está serializado no perfil no disco dela
# (`triggers.left.mode`, validado contra PRESET_FACTORIES pelo `_validate_mode`
# em `profiles/schema.py:220`), no IPC (`daemon/ipc_handlers.py`, comando
# `trigger.set`) e no protocolo UDP (`daemon/udp_server.py`). Trocar um `name`
# faz os perfis que ela já salvou pararem de abrir.
#
# O `label` é só texto de tela — e tem teto MEDIDO de 22 caracteres. No piso de
# 1040px a grade de três colunas dá 139px de texto por botão; o 23o caractere
# quebra o rótulo em duas linhas e sobe o mínimo da grade de 306px para 357px,
# que é o mecanismo da barra de rolagem descrito em
# `app/widgets/segmented_selector.py:168-180`. O portão que cobra os dois
# contratos é `tests/unit/test_gatilho_palavra_rotulos.py`.
PRESETS: tuple[TriggerPresetSpec, ...] = (
    TriggerPresetSpec(
        "Off", "Desligado", params=(),
        description="Sem resistência.",
    ),
    TriggerPresetSpec(
        "Rigid", "Rígido",
        params=(_pos(5), _force(0, 255, 200)),
        description="Barreira rígida numa posição fixa.",
    ),
    TriggerPresetSpec(
        "SimpleRigid", "Rígido simples",
        params=(_strength(6),),
        description="Atalho do Rígido, com uma só escala de 0 a 8.",
    ),
    TriggerPresetSpec(
        "Pulse", "Pulso", params=(),
        description="Pulso único.",
    ),
    TriggerPresetSpec(
        "PulseA", "Pulso (curva A)",
        params=(_start(0, 9, 2), _end(1, 9, 7), _force(0, 255, 180)),
        description="Pulso entre duas posições (curva A).",
    ),
    TriggerPresetSpec(
        "PulseB", "Pulso (curva B)",
        params=(_start(0, 9, 2), _end(1, 9, 7), _force(0, 255, 180)),
        description="Pulso entre duas posições (curva B).",
    ),
    TriggerPresetSpec(
        "Resistance", "Resistência",
        params=(_start(0, 9, 3), _force_0_8(5)),
        description="Resistência constante a partir de uma posição.",
    ),
    TriggerPresetSpec(
        # DECISÃO DELA, 07/08/2026 (resposta 6): "Arco" sozinho é ambíguo em
        # português (arco de círculo, arco elétrico). O `name` em inglês fica —
        # ele é contrato de disco, IPC e protocolo UDP dos mods, e o perfil dela o lê.
        "Bow", "Arco de flecha (Bow)",
        params=(
            TriggerParamSpec("start", "Início", 0, 8, 1),
            TriggerParamSpec("end", "Fim", 1, 9, 7),
            TriggerParamSpec("force", "Força do arco", 0, 8, 6),
            TriggerParamSpec("snap", "Disparo", 0, 8, 7),
        ),
        description="Tensão crescente com disparo ao soltar.",
    ),
    TriggerPresetSpec(
        "Galloping", "Galope",
        params=(
            TriggerParamSpec("start", "Início", 0, 8, 0),
            TriggerParamSpec("end", "Fim", 1, 9, 9),
            TriggerParamSpec("first_foot", "Pata 1", 0, 7, 7),
            TriggerParamSpec("second_foot", "Pata 2", 0, 7, 7),
            _frequency(10),
        ),
        description="Cadência de galope entre duas posições.",
    ),
    TriggerPresetSpec(
        "SemiAutoGun", "Arma semi-automática",
        params=(
            TriggerParamSpec("start", "Início", 2, 7, 3),
            TriggerParamSpec("end", "Fim", 3, 8, 6),
            _force_0_8(5),
        ),
        description="Rebote curto de arma semi-auto.",
    ),
    TriggerPresetSpec(
        "AutoGun", "Arma automática",
        # TRIGGER-CANON-01: era `_pos(2)`, cujo `name` é "position" — e a
        # factory `auto_gun` recebe `start`. Pelo caminho POSICIONAL ninguém
        # notava (a posição batia); pelo NOMEADO ele levantava
        # `TypeError: auto_gun() got an unexpected keyword argument 'position'`.
        # O `name` do PRESET é contrato e não mudou; o do parâmetro tinha de
        # ser o kwarg da factory desde sempre.
        params=(
            _start(0, 9, 2),
            _strength(6),
            _frequency(60),
        ),
        description="Vibração contínua de arma automática.",
    ),
    TriggerPresetSpec(
        "Machine", "Metralhadora",
        params=(
            _start(0, 9, 0),
            _end(1, 9, 9),
            TriggerParamSpec("amp_a", "Amplitude A", 0, 255, 3),
            TriggerParamSpec("amp_b", "Amplitude B", 0, 255, 3),
            _frequency(50),
            TriggerParamSpec("period", "Período", 0, 255, 8),
        ),
        description="Metralhadora com dois picos de amplitude.",
    ),
    TriggerPresetSpec(
        "Feedback", "Ponto duro",
        params=(_pos(5), _strength(4)),
        description="Barreira a partir de uma posição, com força de 0 a 8.",
    ),
    TriggerPresetSpec(
        # DECISÃO DELA, 07/08/2026 (resposta 6): "Arma" não separava este modo
        # de "Arma automática" nem de "Arma semi-automática" — três botões da
        # mesma grade começavam pela mesma palavra.
        "Weapon", "Disparo (Weapon)",
        params=(_start(0, 9, 2), _end(1, 9, 5), _force(0, 255, 200)),
        description="Disparo de arma padrão.",
    ),
    TriggerPresetSpec(
        "Vibration", "Vibração",
        params=(_pos(3), TriggerParamSpec("amplitude", "Amplitude", 0, 8, 4), _frequency(40)),
        description="Vibração contínua com amplitude e frequência.",
    ),
    TriggerPresetSpec(
        "SlopeFeedback", "Rampa de força",
        params=(
            _start(0, 9, 1),
            _end(1, 9, 8),
            TriggerParamSpec("start_strength", "Intensidade no início", 1, 8, 2),
            TriggerParamSpec("end_strength", "Intensidade no fim", 1, 8, 7),
        ),
        description="Firmeza que varia em rampa entre duas posições.",
    ),
    TriggerPresetSpec(
        "MultiPositionFeedback", "Curva de força",
        # TRIGGER-CANON-01: os defaults eram TODOS zero, e zero é ZONA
        # INATIVA — escolher este preset na tela e aplicar mandava "nenhuma
        # zona ativa", que o firmware honra fazendo nada. A rampa 0..8 é o
        # exemplo canônico do próprio `_flatten_multi_position`, e é o que
        # "curva de força" quer dizer: firmeza crescente ao longo do curso.
        params=tuple(
            TriggerParamSpec(
                f"pos_{i}", f"Posição {i}", 0, 8, _RAMPA_PADRAO[i]
            )
            for i in range(10)
        ),
        description="Intensidade customizada por cada uma das 10 posições.",
    ),
    TriggerPresetSpec(
        "MultiPositionVibration", "Vibração por posição",
        params=(
            _frequency(40),
            # Idem: zero em todas as posições é nenhuma zona ativa.
            *(
                TriggerParamSpec(
                    f"pos_{i}", f"Posição {i}", 0, 8, _RAMPA_PADRAO[i]
                )
                for i in range(10)
            ),
        ),
        description="Vibração com perfil de amplitude por posição.",
    ),
    TriggerPresetSpec(
        # DECISÃO DELA, 07/08/2026 (resposta 5): "Personalizado (avançado)" tem
        # 24 caracteres e era o rótulo mais comprido da grade — quebrava a linha
        # no piso da janela e subia a altura mínima. "Montar do zero" (14) cabe,
        # é verbo do vocabulário dela e diz o que o modo faz. O aviso "avançado"
        # desceu para a descrição, que é onde há espaço para ele.
        "Custom", "Montar do zero",
        params=(
            TriggerParamSpec("mode", "Modo (byte cru)", 0, 255, 0),
            *(
                TriggerParamSpec(
                    f"force_{i}", f"Força {i}", 0, 255, 0
                )
                for i in range(7)
            ),
        ),
        description=(
            "Avançado: envia os valores crus para o controle — 1 modo e 7 "
            "forças."
        ),
    ),
)


def get_spec(name: str) -> TriggerPresetSpec | None:
    for spec in PRESETS:
        if spec.name == name:
            return spec
    return None


def preset_to_positional_params(spec: TriggerPresetSpec, values: dict[str, int]) -> list[int]:
    """Converte dict {param_name: valor} em lista posicional na ordem do spec."""
    return [values.get(p.name, p.default) for p in spec.params]


# ---------------------------------------------------------------------------
# Adapter pra presets que exigem coleções (multi_position_*):
# converter dict com chaves pos_0..pos_9 em lista única.
# ---------------------------------------------------------------------------


def preset_to_factory_args(
    spec: TriggerPresetSpec, values: dict[str, int]
) -> dict[str, object] | list[int]:
    """Formato aceito por `build_from_name`: positional list ou dict nomeado.

    Para multi_position_*: monta a lista `strengths`. Para Custom: monta
    `forces` tupla. Demais: positional list respeitando a ordem dos params.
    """
    if spec.name == "MultiPositionFeedback":
        strengths = [values.get(f"pos_{i}", 0) for i in range(10)]
        return {"strengths": strengths}
    if spec.name == "MultiPositionVibration":
        strengths = [values.get(f"pos_{i}", 0) for i in range(10)]
        return {
            "frequency": values.get("frequency", 0),
            "strengths": strengths,
        }
    if spec.name == "Custom":
        forces = tuple(values.get(f"force_{i}", 0) for i in range(7))
        return {"mode": values.get("mode", 0), "forces": forces}
    return preset_to_positional_params(spec, values)


__all__ = [
    "PRESETS",
    "TriggerParamSpec",
    "TriggerPresetSpec",
    "get_spec",
    "preset_to_factory_args",
    "preset_to_positional_params",
]
