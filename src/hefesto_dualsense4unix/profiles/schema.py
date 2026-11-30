"""Schema de perfil v1 com pydantic."""
from __future__ import annotations

import functools
import os
import re
from collections.abc import Collection, Mapping, Sequence
from datetime import datetime
from typing import Annotated, Any, Final, Literal, NamedTuple

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PrivateAttr,
    SerializerFunctionWrapHandler,
    field_validator,
    model_serializer,
    model_validator,
)

from hefesto_dualsense4unix.profiles.formas_de_haptica import ESCOLHAS as FORMAS_DE_HAPTICA
from hefesto_dualsense4unix.profiles.steam_app import steam_appid_from_wm_class
from hefesto_dualsense4unix.utils.logging_config import get_logger

MascaraDeGamepad = Literal["dualsense", "xbox", "nintendo"]

RUMBLE_CUSTOM_MULT_MAX = 2.0


def _casa_sem_caixa(valor: object, aceitos: list[str]) -> bool:
    """Pertence-à-lista SEM diferenciar maiúsculas de minúsculas."""
    alvo = str(valor or "").casefold()
    if not alvo:
        return False
    return any(alvo == item.casefold() for item in aceitos)


@functools.lru_cache(maxsize=256)
def _padrao_do_titulo(fonte: str) -> re.Pattern[str] | None:
    """O padrão compilado do título, guardado por expressão; None se a expressão não compila."""
    padrao: re.Pattern[str] | None
    try:
        padrao = re.compile(fonte, re.IGNORECASE)
    except re.error:
        padrao = None
    return padrao


class MatchCriteria(BaseModel):
    """Casamento por critérios específicos (V2-8, V2-10).

    - AND entre campos preenchidos.
    - OR dentro de cada lista.
    - Campos None/[] são ignorados na avaliação.
    - `window_title_regex` usa `re.search` (V2-10); padrões com `.*`
      continuam válidos mas redundantes.
    - `process_name` casa com basename de `/proc/PID/exe` (V2-9).
    - A comparação IGNORA maiúsculas/minúsculas nos três campos (R-12).
    """

    model_config = ConfigDict(extra="forbid")

    type: Literal["criteria"] = "criteria"
    window_class: list[str] = Field(default_factory=list)
    window_title_regex: str | None = None
    process_name: list[str] = Field(default_factory=list)

    @field_validator("window_title_regex", mode="after")
    @classmethod
    def _validate_window_title_regex(cls, value: str | None) -> str | None:
        """Recusa na gravação a expressão que não compila, para todo chamador."""
        if value:
            try:
                re.compile(value, re.IGNORECASE)
            except re.error as exc:
                raise ValueError(
                    f"expressão inválida no título da janela: {exc} (posição {exc.pos})"
                ) from exc
        return value

    def matches(self, window_info: dict[str, Any]) -> bool:
        conditions: list[bool] = []
        if self.window_class:
            conditions.append(
                _casa_sem_caixa(window_info.get("wm_class"), self.window_class)
            )
        if self.window_title_regex:
            title = window_info.get("wm_name", "") or ""
            padrao = _padrao_do_titulo(self.window_title_regex)
            conditions.append(padrao is not None and padrao.search(title) is not None)
        if self.process_name:
            conditions.append(
                _casa_sem_caixa(window_info.get("exe_basename"), self.process_name)
            )
        if not conditions:
            return False
        return all(conditions)


class MatchAny(BaseModel):
    """Sentinel explícito para o perfil fallback (V2-8)."""

    model_config = ConfigDict(extra="forbid")

    type: Literal["any"] = "any"

    def matches(self, window_info: dict[str, Any]) -> bool:
        return True


class MatchManual(BaseModel):
    """Sentinel explícito de perfil SÓ-MANUAL: nunca casa com janela nenhuma."""

    model_config = ConfigDict(extra="forbid")

    type: Literal["manual"] = "manual"

    def matches(self, window_info: dict[str, Any]) -> bool:
        return False


Match = MatchCriteria | MatchAny | MatchManual


class TriggerConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: str
    params: list[int] | list[list[int]] = Field(default_factory=list)
    _motivo_da_recusa: str | None = PrivateAttr(default=None)

    @field_validator("mode", mode="after")
    @classmethod
    def _validate_mode(cls, value: str) -> str:
        """Rejeita modos fora do conjunto canônico aceito por `build_from_name`.

        O registro de fábricas (`PRESET_FACTORIES`) é a fonte única de verdade
        dos modos válidos — inclui "Off", "Custom", "MultiPositionFeedback" etc.
        Sem esta checagem, um typo no `mode` (ex.: "Galoping") passa pela
        validação do perfil e só explode com `ValueError` lá no `apply()`, em
        runtime, longe da origem do erro. Import lazy de `core.trigger_effects`
        evita ciclo de import com `profiles.schema`.
        """
        from hefesto_dualsense4unix.core.trigger_effects import PRESET_FACTORIES

        if value not in PRESET_FACTORIES:
            validos = ", ".join(sorted(PRESET_FACTORIES))
            raise ValueError(
                f"modo de trigger desconhecido: {value!r} "
                f"(modos válidos: {validos})"
            )
        return value

    @field_validator("params", mode="after")
    @classmethod
    def _validate_params(
        cls, value: list[int] | list[list[int]]
    ) -> list[int] | list[list[int]]:
        """Aceita dois formatos canônicos, rejeita mistura."""
        if not value:
            return value
        first = value[0]
        if isinstance(first, list):
            for idx, item in enumerate(value):
                if not isinstance(item, list):
                    raise ValueError(
                        "params aninhado exige todos os elementos como list[int]; "
                        f"índice {idx} tem tipo {type(item).__name__}"
                    )
                for jdx, num in enumerate(item):
                    if not isinstance(num, int) or isinstance(num, bool):
                        raise ValueError(
                            f"params aninhado: elemento [{idx}][{jdx}] deve ser int, "
                            f"recebeu {type(num).__name__}"
                        )
        else:
            for idx, item in enumerate(value):
                if not isinstance(item, int) or isinstance(item, bool):
                    raise ValueError(
                        f"params simples: elemento [{idx}] deve ser int, "
                        f"recebeu {type(item).__name__}"
                    )
        return value

    @model_validator(mode="after")
    def _vibracao_por_posicao_antiga_carrega_no_piso(self) -> TriggerConfig:
        """O perfil de antes da recusa da frequência 0 carrega com a frequência 40.

        `multi_position_vibration` recusa frequência 0 com amplitude (o controle lê o
        bloco como desligado), e o perfil gravado antes disso só explodia no `apply()`,
        derrubando o perfil inteiro por causa de um gatilho. Aqui, onde o perfil
        nasce, a frequência 0 com alguma amplitude vira a do padrão da tela (40), sem
        aviso, como os outros perfis antigos. Só o formato simples guarda a frequência
        (na posição 0, a que o `build_from_name` lê); o aninhado já sai com 40.
        Frequência não zero e amplitudes todas 0 ficam como estão.
        """
        if self.mode != "MultiPositionVibration" or not self.params or self.is_nested:
            return self
        simples = [int(x) for x in self.params if isinstance(x, int)]
        if simples and simples[0] == 0 and any(x > 0 for x in simples[1:]):
            from hefesto_dualsense4unix.core.trigger_effects import (
                FREQUENCIA_PADRAO_DA_VIBRACAO_POR_POSICAO,
            )

            self.params = [FREQUENCIA_PADRAO_DA_VIBRACAO_POR_POSICAO, *simples[1:]]
        return self

    @model_validator(mode="after")
    def _o_que_o_controle_nao_aceita_carrega_desligado(self) -> TriggerConfig:
        """O lado que o `build_from_name` não monta carrega como `Off`, com o motivo guardado.

        A aridade e a faixa de cada modo só o `build_from_name` e as fábricas conhecem. Aqui,
        onde o perfil nasce, o efeito é montado por ele: o gatilho escrito à mão, de outra
        versão ou importado que o controle não aceita vira `Off`, e o resto do perfil carrega e
        ativa. O motivo fica em :attr:`motivo_da_recusa` (não vai ao disco), e a ativação o leva
        ao relatório. Roda depois da regra da frequência 0, que traduz em vez de desligar.
        """
        from hefesto_dualsense4unix.core.trigger_effects import build_from_name

        try:
            build_from_name(self.mode, self.params)
        except Exception as exc:
            self._motivo_da_recusa = f"{self.mode} {list(self.params)}: {exc}"
            self.mode = MODO_SEM_EFEITO_DO_GATILHO
            self.params = []
        return self

    @property
    def motivo_da_recusa(self) -> str | None:
        """Por que o gatilho escrito virou `Off` na carga; `None` quando ele montou."""
        return self._motivo_da_recusa

    @property
    def is_nested(self) -> bool:
        """True quando `params` está no formato aninhado `list[list[int]]`."""
        return bool(self.params) and isinstance(self.params[0], list)


MODO_DE_NASCIMENTO_DO_GATILHO = "Off"
PARAMS_DE_NASCIMENTO_DO_GATILHO: list[int] = []


def _gatilho_de_nascimento() -> TriggerConfig:
    """O gatilho de um perfil sem opinião: o «—» (`Off`), nos dois lados. Um lugar só."""
    return TriggerConfig(
        mode=MODO_DE_NASCIMENTO_DO_GATILHO,
        params=list(PARAMS_DE_NASCIMENTO_DO_GATILHO),
    )


MODO_AUTOMATICO = "automatico"  # (noqa-acento)
MODO_PERSONALIZADO = "personalizado"
ModoDaAba = Annotated[str, Field(pattern=r"^(automatico|personalizado|extensao:[a-z0-9][a-z0-9_-]{0,31})$")]  # noqa: E501  # (noqa-acento)
AlvoDoPerfil = Literal["jogos", "navegacao", "programas", "eventos"]
EventoDoPerfil = Literal[
    "cena", "menu", "pausa", "controle_conectado", "programa_aberto", "hora_marcada", "meu_comando",
]


class TriggersConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    left: TriggerConfig = Field(default_factory=_gatilho_de_nascimento)
    right: TriggerConfig = Field(default_factory=_gatilho_de_nascimento)
    modo: ModoDaAba | None = None
    intensidade: float | None = Field(default=None, ge=0.0, le=RUMBLE_CUSTOM_MULT_MAX)

    @model_serializer(mode="wrap")
    def _sem_intensidade_a_chave_nem_aparece(
        self, handler: SerializerFunctionWrapHandler
    ) -> Any:
        """Gatilho sem intensidade própria sai do dump IDÊNTICO ao que era."""
        dados = handler(self)
        if isinstance(dados, dict) and dados.get("intensidade") is None:
            dados.pop("intensidade", None)
        return dados


BASES_DA_LUZ = ("respirar", "piscar", "arco-iris", "batimento", "chama", "mare", "onda", "relampago")  # noqa: E501
BASES_DA_MAO_DA_LUZ = ("reage-ao-botao", "inclinacao", "dedo-no-touchpad")
BASES_DO_SOM_DA_LUZ = ("ao-som",)
BASES_DE_AMBIENTE_DA_LUZ = ("aurora", "estrelas", "cor-da-bateria", "cor-da-temperatura")
BASES_DOS_PERIFERICOS_DA_LUZ = ("ondulacao", "vaivem", "enche", "respira-em-cores")
BASES_NOVAS_DA_LUZ = BASES_DA_MAO_DA_LUZ + BASES_DO_SOM_DA_LUZ + BASES_DE_AMBIENTE_DA_LUZ
TODAS_AS_BASES_DA_LUZ = BASES_DA_LUZ + BASES_NOVAS_DA_LUZ + BASES_DOS_PERIFERICOS_DA_LUZ
BASES_SEM_COR_DA_LUZ = ("arco-iris", "inclinacao", "dedo-no-touchpad", "cor-da-bateria",
                        "cor-da-temperatura", "respira-em-cores")
RITMO_MINIMO_DA_LUZ = 1
RITMO_MAXIMO_DA_LUZ = 10
RITMO_PADRAO_DA_LUZ = 4
TETO_DE_CORES_DO_EFEITO = 8
_COR_DO_EFEITO = re.compile(r"^[0-9A-Fa-f]{6}$")


class EfeitoDaLuz(NamedTuple):
    """O efeito de luz de um controle, lido do texto que o perfil guarda."""

    base: str
    cores: tuple[tuple[int, int, int], ...]
    ritmo: int


def escrever_o_efeito_da_luz(base: str, cores: list[str] | tuple[str, ...], ritmo: int) -> str:
    """O texto que o perfil guarda: ``base;RRGGBB,RRGGBB;ritmo``.

    O efeito viaja inteiro no perfil, sem apontar para a biblioteca da interface: o perfil
    exportado para outro computador anima do mesmo jeito.
    """
    hexes = ",".join(c.lstrip("#").upper() for c in cores)
    return f"{base};{hexes};{int(ritmo)}"


def ler_o_efeito_da_luz(texto: object) -> EfeitoDaLuz | None:
    """O efeito do texto do perfil, ou ``None`` quando ele não é um efeito válido."""
    if not isinstance(texto, str):
        return None
    partes = texto.split(";")
    if len(partes) != 3:
        return None
    base, brutas, ritmo_cru = (p.strip() for p in partes)
    if base not in TODAS_AS_BASES_DA_LUZ:
        return None
    nomes = [c for c in brutas.split(",") if c] if brutas else []
    if len(nomes) > TETO_DE_CORES_DO_EFEITO or not all(_COR_DO_EFEITO.match(c) for c in nomes):
        return None
    if base not in BASES_SEM_COR_DA_LUZ and not nomes:
        return None
    if not (ritmo_cru.isascii() and ritmo_cru.isdigit()):
        return None
    ritmo = int(ritmo_cru)
    if not (RITMO_MINIMO_DA_LUZ <= ritmo <= RITMO_MAXIMO_DA_LUZ):
        return None
    cores = tuple((int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)) for c in nomes)
    return EfeitoDaLuz(base, cores, ritmo)


class LedsConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lightbar: tuple[int, int, int] = (0, 0, 0)
    player_leds: list[bool] = Field(default_factory=lambda: [False] * 5)
    lightbar_brightness: float = Field(default=1.0, ge=0.0, le=1.0)
    auto_player_colors: bool = True
    lightbar_para_o_numero: int | None = None
    player_led_brightness: Literal["fraco", "medio", "forte"] = "fraco"  # (noqa-acento)
    modo: ModoDaAba | None = None
    efeito: str | None = None

    @field_validator("efeito")
    @classmethod
    def _efeito_legivel(cls, value: str | None) -> str | None:
        return value if ler_o_efeito_da_luz(value) is not None else None

    @field_validator("lightbar")
    @classmethod
    def _rgb_bytes(cls, value: tuple[int, int, int]) -> tuple[int, int, int]:
        if len(value) != 3:
            raise ValueError("lightbar precisa 3 componentes")
        for idx, b in enumerate(value):
            if not (0 <= b <= 255):
                raise ValueError(f"lightbar[{idx}] fora de byte: {b}")
        return value

    @field_validator("player_leds")
    @classmethod
    def _player_leds_len(cls, value: list[bool]) -> list[bool]:
        if len(value) != 5:
            raise ValueError(f"player_leds precisa 5 flags, recebeu {len(value)}")
        return value


def com_o_brilho_das_luzes_de(antes: LedsConfig | None, novos: LedsConfig) -> LedsConfig:
    """`novos` com o brilho das luzes de número que o override `antes` guardava."""
    campo = "player_led_brightness"
    if antes is None or campo not in antes.model_fields_set:
        return novos
    if campo in novos.model_fields_set:
        return novos
    return novos.model_copy(update={campo: antes.player_led_brightness})


def _conferir_custom_mult(policy: str | None, custom_mult: float | None) -> None:
    """A regra do ``custom_mult`` das duas bordas (a seção global e a peça): faixa e coerência.

    ``custom_mult`` fora de ``policy="custom"`` é erro semântico (o valor seria
    silenciosamente ignorado pelo daemon): a borda recusa o par incoerente cedo.
    """
    if custom_mult is None:
        return
    if not (0.0 <= custom_mult <= RUMBLE_CUSTOM_MULT_MAX):
        raise ValueError(
            f"custom_mult fora de [0.0, {RUMBLE_CUSTOM_MULT_MAX}]: {custom_mult}"
        )
    if policy != "custom":
        raise ValueError(
            f"custom_mult só é válido com policy='custom' (policy={policy!r})"
        )


class RumbleConfig(BaseModel):
    """Seção de rumble do perfil."""

    model_config = ConfigDict(extra="forbid")

    passthrough: bool = True
    policy: Literal["economia", "balanceado", "max", "auto", "custom"] | None = None
    custom_mult: float | None = None
    modo: ModoDaAba | None = None

    @model_serializer(mode="wrap")
    def _o_modo_sem_escolha_nao_vai_ao_disco(
        self, handler: SerializerFunctionWrapHandler
    ) -> Any:
        """Sem modo escolhido, a seção sai IDÊNTICA à de antes (QUEM-E-QUEM-02)."""
        dados = handler(self)
        if isinstance(dados, dict) and dados.get("modo") is None:
            dados.pop("modo", None)
        return dados

    @model_validator(mode="after")
    def _validate_custom_mult(self) -> RumbleConfig:
        """Range de ``custom_mult`` + coerência com ``policy``.

        ``custom_mult`` fora de ``policy="custom"`` é erro semântico (o valor
        seria silenciosamente ignorado pelo daemon) — rejeitamos cedo, na
        borda do schema, com mensagem clara.
        """
        _conferir_custom_mult(self.policy, self.custom_mult)
        return self


CAMPOS_DA_MIRA_ANTIGA: Final[frozenset[str]] = frozenset(
    {"sensibilidade", "eixo_horizontal", "teto_graus_s", "acelerometro"}
)
TETO_DA_MIRA_ANTIGA: Final = 220.0
SENSIBILIDADE_ANTIGA_PADRAO: Final = 6
SENSIBILIDADE_NOVA_PADRAO: Final = 4


def sensibilidade_da_mira_nova(antiga: int) -> int:
    """A sensibilidade de 1 a 12 na escala de 0 a 10: o padrão velho é o padrão novo."""
    if antiga == SENSIBILIDADE_ANTIGA_PADRAO:
        return SENSIBILIDADE_NOVA_PADRAO
    return max(1, min(10, round(antiga * 10 / 12)))


def sensibilidade_da_mira_antiga(horizontal: int, vertical: int) -> int:
    """O caminho de volta, para quem ainda fala 1 a 12: o maior dos dois eixos."""
    nova = max(horizontal, vertical)
    if nova == SENSIBILIDADE_NOVA_PADRAO:
        return SENSIBILIDADE_ANTIGA_PADRAO
    return max(1, round(nova * 12 / 10))


class ProfileMovimentoConfig(BaseModel):
    """A mira por MOVIMENTO por perfil — MOVIMENTO-EM-QUALQUER-MASCARA-01.

    Aditiva ao schema v1 (sem bump de versão), mesmo contrato do `mouse` e do
    `remapeamento`: perfil sem a seção não tem opinião, e ativá-lo NÃO liga
    mira nenhuma.

    POR QUE A TRADUÇÃO NÃO NASCE LIGADA, e a NASCE-LIGADO-01 exige a justificativa
    escrita: a tradução é um ARRANJO, não uma feature do aparelho. A regra
    *"nasce ligado"* vale para o que o plástico já faz — o microfone, o giro, a
    vibração. Ligar a tradução sem pedido moveria a câmera de todo jogo que o usuário
    já joga quando o controle se mexesse na mesa; e no caminho `uhid`, onde a
    IMU nativa já chega ao jogo, a tradução criaria DOIS giros e a câmera andaria em
    dobro. O arranjo é de quem usa.

    NO PERFIL E POR CONTROLE — A-MIRA-POR-MOVIMENTO-NA-TELA-01 (23/09/2026).
    Esta seção nasceu só global, pelo precedente do `remapeamento`; a palavra
    de produto pôs o chip «Mira Virtual» no cartão de CADA controle, e o override
    entrou em `ControllerOverrides.movimento` com ESTA mesma classe, sem
    migração. A peça sobrepõe o perfil campo a campo — só os campos que o usuário
    escreveu (`roteador_de_movimento.arranjo_da_peca`).
    """

    model_config = ConfigDict(extra="forbid")

    destino: Literal["nenhum", "analogico_direito", "analogico_esquerdo", "mouse"] = (
        "nenhum"
    )
    sensibilidade_h: int = Field(default=4, ge=0, le=10)
    sensibilidade_v: int = Field(default=4, ge=0, le=10)
    inverter_horizontal: bool = False
    inverter_vertical: bool = False
    zona_morta_graus_s: float = Field(default=3.0, ge=0.0, le=60.0)
    velocidade_do_jogo: float = Field(default=180.0, gt=0.0, le=2000.0)
    piso: float = Field(default=0.27, ge=0.0, le=1.0)
    pixels_por_grau: float = Field(default=12.0, gt=0.0, le=200.0)
    gatilho: str | None = None
    toque: Literal["nenhum", "cursor", "zonas"] = "nenhum"
    mesmo_parado: bool = False
    lado: Literal["analogico_esquerdo", "analogico_direito"] = "analogico_direito"

    @model_validator(mode="before")
    @classmethod
    def _a_secao_antiga_vira_a_da_mira_nova(cls, dados: Any) -> Any:
        """Lê a forma de antes de 06/11, sem ligar nem desligar nada; a seção nova passa intacta.

        A forma antiga se reconhece pelos campos que saíram, e a migração não os devolve: ler de
        novo não muda nada, e um `inverter_*` da forma nova nunca é tocado.
        """
        if not isinstance(dados, Mapping):
            return dados
        if not CAMPOS_DA_MIRA_ANTIGA & set(dados):
            return dados
        novos = {k: v for k, v in dados.items() if k not in CAMPOS_DA_MIRA_ANTIGA}
        if isinstance(dados.get("sensibilidade"), int):
            sens = sensibilidade_da_mira_nova(dados["sensibilidade"])
            novos.setdefault("sensibilidade_h", sens)
            novos.setdefault("sensibilidade_v", sens)
        teto = dados.get("teto_graus_s", TETO_DA_MIRA_ANTIGA)
        if teto != TETO_DA_MIRA_ANTIGA:
            novos.setdefault("velocidade_do_jogo", teto)
        for inverter in ("inverter_horizontal", "inverter_vertical"):
            if novos.get(inverter) is True:
                novos[inverter] = False
        return novos

    @model_serializer(mode="wrap")
    def _o_que_nao_foi_escrito_nao_vai_ao_disco(
        self, handler: SerializerFunctionWrapHandler
    ) -> Any:
        """Sem escrita, o campo herda: só o que a peça escolheu vai ao arquivo."""
        dados = handler(self)
        if isinstance(dados, dict):
            for novo in ("sensibilidade_h", "sensibilidade_v", "velocidade_do_jogo", "piso",
                         "toque", "mesmo_parado", "lado", "ganho_minimo", "ganho_maximo"):
                if novo not in self.model_fields_set:
                    dados.pop(novo, None)
        return dados

    @field_validator("destino", mode="after")
    @classmethod
    def _o_cursor_fora_da_navegacao_e_o_analogico_direito(cls, value: str) -> str:
        """O destino «mouse» é o analógico direito — A-MIRA-NA-NAVEGACAO-02."""
        return "analogico_direito" if value == "mouse" else value

    @field_validator("gatilho")
    @classmethod
    def _o_gatilho_e_um_botao_que_o_jogo_conhece(cls, value: str | None) -> str | None:
        """O gatilho sai do vocabulário do JOGO, e o PS não entra."""
        if value is None:
            return None
        from hefesto_dualsense4unix.core.remapeamento_de_botao import REMAPEAVEIS

        if value not in REMAPEAVEIS:
            raise ValueError(
                f"gatilho desconhecido: {value!r} "
                f"(conhecidos: {', '.join(sorted(REMAPEAVEIS))})"
            )
        return value
    ganho_minimo: float = Field(default=1.0, ge=0.0, le=5.0)
    ganho_maximo: float = Field(default=1.0, ge=0.0, le=5.0)


class PassoDeSequencia(BaseModel):
    """Um botão da sequência e quanto esperar até o seguinte (zero = o seguinte sai junto)."""

    model_config = ConfigDict(extra="forbid")

    botao: str
    ms: int = Field(default=0, ge=0, le=5000)


class SequenciaDeBotao(BaseModel):
    """O que um botão toca no pad virtual (O-BOTAO-GRAVA-E-TOCA-UMA-SEQUENCIA-01).

    ``jeito`` diz como o aperto a toca (uma vez, repetida enquanto segura, ou ligada e desligada)
    e ``ritmo`` a pressa da ativação em cima dos tempos gravados (``core/ativacao_de_botao``).
    """

    model_config = ConfigDict(extra="forbid")

    passos: list[PassoDeSequencia] = Field(min_length=1, max_length=32)
    jeito: Literal["uma_vez", "repete", "alterna"] = "uma_vez"
    ritmo: Literal["gravado", "rapido", "devagar"] = "gravado"


class ProfileAtivacaoConfig(BaseModel):
    """Como o botão ativa, por perfil (O-BOTAO-ALTERNA-REPETE-E-ENTENDE-TOQUE-LONGO-E-DUPLO-01).

    Aditiva ao schema v1: perfil sem a seção não tem opinião, e todo botão passa como o
    controle o aperta. Um botão tem UM modo: ``alternar`` (um toque segura, outro solta),
    ``repetir`` (segurado, aperta e solta sozinho) ou um gesto, ``longo``/``duplo``, que
    dispara OUTRO botão (o toque curto continua o dele). Os tempos são de quem usa; a faixa
    é a mesma que o motor aplica (``core/ativacao_de_botao``). Sobre a peça, campo a campo.
    """

    model_config = ConfigDict(extra="forbid")

    alternar: list[str] = Field(default_factory=list)
    repetir: list[str] = Field(default_factory=list)
    longo: dict[str, str] = Field(default_factory=dict)
    duplo: dict[str, str] = Field(default_factory=dict)
    longo_ms: int = Field(default=500, ge=150, le=3000)
    duplo_ms: int = Field(default=300, ge=100, le=1000)
    repete_apos_ms: int = Field(default=500, ge=100, le=3000)
    repete_por_segundo: int = Field(default=6, ge=1, le=20)
    repique_ms: int = Field(default=0, ge=0, le=1000)
    aperto_minimo_ms: int = Field(default=0, ge=0, le=500)
    travar: list[str] = Field(default_factory=list)
    ps_travado_ms: int = Field(default=0, ge=0, le=3000)
    sequencia: dict[str, SequenciaDeBotao] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _um_botao_um_modo(self) -> ProfileAtivacaoConfig:
        """Botão que o jogo não conhece, dois modos num botão, gesto que dispara o próprio botão."""
        from hefesto_dualsense4unix.core.ativacao_de_botao import recusar

        motivo = recusar(self.alternar, self.repetir, self.longo, self.duplo, self.travar,
                         self.sequencia)
        if motivo:
            raise ValueError(f"ativacao: {motivo}")
        return self


class ProfileAnalogicosConfig(BaseModel):
    """Zona morta, curva, sensibilidade, inversão, troca e uma mão só dos analógicos e gatilhos.

    Aditiva ao schema v1 (OS-ANALOGICOS-DO-JOGO-GANHAM-ZONA-MORTA-CURVA-E-UMA-MAO-01): perfil
    sem a seção entrega ao jogo exatamente o que o controle entrega. Os valores em ``%``;
    ``inverter`` diz os eixos do analógico FÍSICO (``lx``, ``ly``, ``rx``, ``ry``). A mão é
    predefinição: a direita troca os lados, e as duas mandam o giro olhar pelo lado que sobra
    (``core/curva_do_analogico``). Sobre a peça, campo a campo.
    """

    model_config = ConfigDict(extra="forbid")

    zona_morta: int = Field(default=0, ge=0, le=50)
    zona_externa: int = Field(default=0, ge=0, le=30)
    curva: Literal["linear", "precisa", "estavel", "digital"] = "linear"
    sensibilidade: int = Field(default=100, ge=50, le=150)
    inverter: list[Literal["lx", "ly", "rx", "ry"]] = Field(default_factory=list)
    trocar: bool = False
    mao: Literal["esquerda", "direita"] | None = None
    gatilho_inicio: int = Field(default=0, ge=0, le=40)
    gatilho_fim: int = Field(default=0, ge=0, le=40)

    @model_validator(mode="after")
    def _a_mao_decide_a_troca(self) -> ProfileAnalogicosConfig:
        """A mão é predefinição: pedir a troca por cima da mão é pedir duas coisas."""
        from hefesto_dualsense4unix.core.curva_do_analogico import recusar

        motivo = recusar(self.trocar, self.mao)
        if motivo:
            raise ValueError(f"analogicos: {motivo}")
        return self


class ProfileCursorConfig(BaseModel):
    """O cursor do controle (O-CURSOR-GANHA-PRECISAO-PERMANENCIA-E-CLIQUE-TRAVADO-01).

    Aditiva ao schema v1: perfil sem a seção anda o cursor como sempre (zona morta 20, curva 1,6).
    ``precisao_botao`` é o botão que, apertado, reduz o cursor e a rolagem a ``precisão`` %; o
    gatilho vale a partir da metade do curso. ``permanencia_ms`` clica sozinho depois de andar e
    parar (zero desliga). ``clique_travado`` é o botão que prende o clique esquerdo num toque e
    o solta no outro. Esses dois botões são do cursor: não clicam nem viram seta junto.
    """

    model_config = ConfigDict(extra="forbid")

    zona_morta: int = Field(default=20, ge=0, le=60)
    curva: float = Field(default=1.6, ge=1.0, le=3.0)
    precisao_botao: str | None = None
    precisao: int = Field(default=30, ge=10, le=100)
    permanencia_ms: int = Field(default=0, ge=0, le=3000)
    clique_travado: str | None = None

    @model_validator(mode="after")
    def _botoes_e_tempo(self) -> ProfileCursorConfig:
        """Botão que o controle não tem, o mesmo botão em dois ofícios, permanência de gatilho."""
        from hefesto_dualsense4unix.core.ativacao_de_botao import ATIVAVEIS

        for campo in ("precisao_botao", "clique_travado"):
            valor = getattr(self, campo)
            if valor is not None and valor not in ATIVAVEIS:
                raise ValueError(f"cursor: {campo} {valor!r} não é um botão do controle")
        if self.precisao_botao is not None and self.precisao_botao == self.clique_travado:
            raise ValueError("cursor: um botão tem um ofício só (precisão ou clique travado)")
        if 0 < self.permanencia_ms < 300:
            raise ValueError("cursor: a permanência abaixo de 300 ms clica sem querer")
        return self


class ProfileMeusToquesTouchpadConfig(BaseModel):
    """O touchpad como fonte dos meus toques (O-TOUCHPAD-VIRA-FONTE-DE-VIBRACAO-01).

    ``leitura`` «desligado» é o de fábrica; «pelos_lados» vibra o motor do lado tocado, e «mistura»
    faz o balanço seguir o dedo. ``altura`` diz o que a altura do dedo faz (força, o contrário, ou
    nada), ``dedo_parado`` se o dedo parado segue vibrando.
    """

    model_config = ConfigDict(extra="forbid")

    leitura: Literal["desligado", "pelos_lados", "mistura"] = "desligado"
    altura: Literal["forca", "invertida", "fixa"] = "forca"
    dedo_parado: Literal["vibra", "so_o_toque"] = "vibra"
    deslize_rapido: bool = True
    clique: bool = True


class ProfileMeusToquesConfig(BaseModel):
    """Os meus toques: o controle vibra a cada entrada de quem joga, além do que o jogo manda.

    Aditiva ao schema v1 (OS-MEUS-TOQUES-VIBRAM-O-CONTROLE-A-CADA-ENTRADA-01): perfil sem a
    seção, ou com ``modo`` «so_o_jogo», vibra só pelo que o jogo pede, como sempre. ``mistura``
    diz como o toque se junta ao jogo (o maior dos dois, ou a soma limitada), ``forca`` é o teto do
    toque em ``%`` e ``analogicos`` diz quando os analógicos vibram (parado inclinado, só
    «posicao» vibra).
    """

    model_config = ConfigDict(extra="forbid")

    modo: Literal["so_o_jogo", "jogo_e_meus_toques", "so_meus_toques"] = "so_o_jogo"
    mistura: Literal["maior", "somar"] = "maior"
    forca: int = Field(default=30, ge=0, le=100)
    analogicos: Literal["desligado", "movimento", "posicao"] = "movimento"
    botoes: bool = True
    gatilhos: bool = True
    chacoalhar: bool = True
    touchpad: ProfileMeusToquesTouchpadConfig = Field(
        default_factory=ProfileMeusToquesTouchpadConfig)


class ProfileMouseConfig(BaseModel):
    """Seção opcional de emulação de mouse por perfil (FEAT-POINT-AND-CLICK-01)."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool
    speed: int = Field(default=6, ge=1, le=12)
    scroll_speed: int = Field(default=1, ge=1, le=5)
    point_and_click: str | None = None

    @field_validator("point_and_click")
    @classmethod
    def _a_escolha_tem_a_forma_da_lista(cls, valor: str | None) -> str | None:
        """A escolha é `molde:<chave>` ou `perfil:<nome>`: a forma da lista da tela."""
        if valor is None:
            return None
        quem, _, resto = valor.partition(":")
        if quem not in ("molde", "perfil") or not resto.strip():
            raise ValueError(
                f"point_and_click: {valor!r} não é `molde:<chave>` nem `perfil:<nome>`")
        return valor


class ProfileMicConfig(BaseModel):
    """Seção opcional de MICROFONE por perfil (MIC-EXPOSE-01, 25/07).

    Aditiva ao schema v1 (sem bump de versão), mesmo contrato do `mouse`:
    perfil sem a seção não tem opinião e ativá-lo NÃO mexe no comportamento
    do botão de mic.

    `button_toggles_system` espelha `DaemonConfig.mic_button_toggles_system`,
    que até aqui era um campo SECRETO: existia no dataclass do lifecycle,
    gateava o subsystem `mic_hotkey` no boot e não aparecia em lugar nenhum —
    nem na GUI, nem no draft, nem no perfil.

    MIC-DA-MESA-ELEICAO-01 (01/09/2026) — O QUE ESTE CAMPO LIGA MUDOU. Ligado
    (default do daemon), apertar o botão do microfone ELEGE o canal de captura
    daquele controle como microfone padrão do sistema, e acende o LED dele
    quando a eleição é conferida. Ele não muta mais nada: o texto anterior
    dizia *"alterna o mute do microfone padrão do sistema"*, e essa é
    exatamente a coisa que o usuário mandou parar de fazer — *"mexendo com ambos os
    canais de áudio é péssimo"*.

    Desligado, o botão não mexe no áudio do sistema — é o que se quer num
    perfil de gravação/live, em que o mute é do OBS/da mesa e um toque
    acidental no controle não pode trocar a captura.

    NÃO confundir com o mudo de microfone do FIRMWARE (`common[9]` do report
    de saída): esse é do kernel e o hefesto deixou de disputá-lo
    (AUDIO-OWNER-01).

    O VOLUME E O MUDO (MIC-VOLUME-01, 16/08/2026)
    ----------------------------------------------
    Pedido, olhando a aba Status: uma barra para o volume do microfone real,
    sem importar se pelo BT ou pelo cabo, e o app sabe sozinho qual caminho
    usar — e, sobre gravar: salvar o perfil ou aplicar no perfil ativo grava
    de fato, e a próxima sessão se lembra disso.

    Até aqui esta seção guardava UM booleano, enquanto a do alto-falante
    (`ProfileSpeakerConfig`) já guardava `volume`, `muted` e `rota`. A
    assimetria aparecia na tela: o alto-falante tinha controle deslizante e
    lembrança, o microfone tinha só um botão.

    **Os dois campos são opcionais, e `None` é "sem opinião".** É o mesmo
    contrato do `mouse` e do `speaker`, e ele importa aqui pelo motivo de
    sempre: um perfil que não pediu nada não pode impor nada. A queixa que
    originou essa regra — a configuração de quem usa nunca era respeitada — vale
    nos dois sentidos.

    **ATIVAR UM PERFIL APLICA O MICROFONE (18/08/2026).** Esta docstring dizia
    que a seção era só lembrança, e que ativar o perfil não tocava no
    microfone. Isso caducou por decisão de produto: microfone, som, touchpad, acelerômetro e
    giroscópio se salvam sempre no perfil, e o contrato antigo era de quando o perfil não tinha
    microfone. Quem aplica é `ProfileManager.apply_mic`.

    **O MUDO NÃO É DO PERFIL — O-MUDO-E-DO-CONTROLE-01.** Os dois campos NÃO
    custam a mesma coisa, e por isso não atravessam pelos mesmos caminhos:

    - `volume` aplica em TODA ativação:
      ele é o ganho da fonte no PipeWire e não apaga luz nenhuma;
    - `muted` não aplica em ativação NENHUMA — nem na troca automática, nem na
      explícita, nem no boot. O mudo é do CONTROLE e mora no `maquina.json`
      (`controles[k].microfone_mudo`, `utils/maquina.py`); a migração
      `loader.o_mudo_do_microfone_vai_para_o_controle` o tira de todo perfil,
      e `ProfileManager.apply_mic` ignora o que um arquivo ainda carregue. O
      campo fica no esquema para esse arquivo carregar, e só.

    Nota datada: a exceção MIC-GRAVACAO-01 (o `muted` atravessava só a troca
    explícita de perfil) foi revogada em 29/09/2026 pela
    O-BOTAO-DO-MIC-SO-OBEDECE-A-MAO-01, na metade O-MUDO-E-DO-CONTROLE-01.

    **`volume` é do CAMINHO, e desde 09/09/2026 também do aparelho.** Ele é o
    volume da fonte de captura no sistema (o source do PipeWire), e por isso
    funciona igual no cabo e no rádio — que é exatamente o "independente de
    saber se tá via bt ou via cabo" do pedido. O segundo degrau é o
    `common[6]` do controle, o ganho de captura do firmware, pela régua única
    `core/backend_pydualsense.byte_do_volume_do_microfone` (MIC-VOLUME-02,
    D-0909-O-VOLUME-DO-MIC-LIGA-O-BYTE-DO-APARELHO). Fato errado substituído
    em 29/09/2026: este bloco dizia que o DualSense não expõe registrador de
    ganho de microfone. O MUDO do firmware é do controle (ver o bloco acima).

    A faixa é 0-100 (por cento), diferente do `volume` do alto-falante, que é
    0-255 porque escreve um byte do report. Aqui o número é de sistema, e usar a
    escala do report seria pedir que o usuário pensasse em bytes.
    """

    model_config = ConfigDict(extra="forbid")

    button_toggles_system: bool
    volume: int | None = Field(default=None, ge=0, le=100)
    muted: bool | None = None
    gain: int | None = Field(default=None, ge=0, le=100)


class ProfileSpeakerConfig(BaseModel):
    """Seção opcional de ALTO-FALANTE por perfil (SOM-02/E4, 29/07).

    Aditiva ao schema v1 (sem bump de versão), mesmo contrato do `mouse` e do
    `mic`: perfil SEM a seção não tem opinião e ativá-lo **não toca no volume
    e não toma a posse** dos bytes de áudio do report de saída. (A frase vale
    para a AUSÊNCIA da seção nos três. Perfil COM seção aplica — inclusive o
    `mic`, desde 18/08/2026.) Tomar posse
    por um perfil que não pediu nada é exatamente o hábito que produziu a
    queixa "a config que eu deixo nunca é respeitada".

    POR QUE ``volume`` É OBRIGATÓRIO (e ``muted`` sozinho é recusado aqui).
    Medido na SOM-02 (armadilha 1) com o `set_speaker_volume` real: uma
    chamada sem `volume` e sem preferência guardada faz o `pref` cair para
    `0`, o efetivo ir a `0` e o estado publicado virar
    ``{'volume': 0, 'muted': True}`` — a posse é tomada E o alto-falante
    tranca em zero, sem que o próprio mudo consiga soltá-lo (armadilha 2:
    `muted=False` restaura a preferência, e a preferência é `0`).

    Um perfil que trouxesse só ``muted`` cairia direto nessa armadilha na
    ativação. A recusa é na BORDA do esquema, e não no applier: a seção sem
    ``volume`` é recusada com mensagem que explica, e o ``Profile`` a derruba na
    carga com aviso no diário (``_o_som_sem_volume_cai_na_carga``, 28/10/2026),
    sem recusar o perfil inteiro. Quem quer "mudo" escreve o volume que quer de
    volta ao clicar em Ativar — que é o que o par
    ``{"volume": 180, "muted": true}`` diz.

    ``muted=True`` manda 0 ao firmware e guarda os 180 como preferência; o
    ``muted=False`` posterior devolve os 180 (medido na sprint).

    A ROTA DE SAÍDA (``rota``), pedido em 09/08/2026: usar o microfone
    do controle e também o canal de saída de som próprio do DualSense. É o
    ``OUTPUT_PATH_SEL`` (``audio_control``, bits 4-5) da referência canônica,
    o mesmo número que o ``rota`` do ``speaker.set`` já carrega:

    ==== ==========================================================
    0    estéreo → fone
    1    canal L → fone (mono)
    2    L → fone, R → ALTO-FALANTE (o caso Zelda; "Sons do jogo")
    3    canal R → alto-falante interno ("Todo o som do PC")
    ==== ==========================================================

    ADITIVO e sem bump de versão, como a seção inteira já é: perfil antigo sem
    o campo carrega com ``rota=None``, que significa **o perfil não opina** — o
    ``common[7]`` guarda a rota de saída E o caminho do microfone, e escrever
    o byte inteiro apagaria o caminho do mic sem ninguém notar
    (``_byte_da_rota``, SOM-ROTA-01).

    **"SEM OPINIÃO CONTINUA SENDO SILÊNCIO" CAIU EM 16/09/2026 — SOM-ROTA-02.**
    Esta linha dizia isso, e a premissa era que não escrever fosse o lado
    neutro. Não é: o default do FIRMWARE é ``SAIDA_ESTEREO_NO_FONE``, e o
    conector está vazio. Medido com a rota do lado do controle — sem rota, nada;
    com a rota escrita, *"Saiu som"*.

    O que mudou não é este campo, é quem responde quando ele cala: o controle
    passou a NASCER em ``ROTA_PADRAO_DO_SOM`` («Sons do jogo») na adoção — um
    ponto de partida até alguém mudar, palavra de produto no mesmo dia. Perfil sem
    rota herda esse nascimento em vez de herdar o fone vazio; perfil COM rota
    continua mandando, e é ele quem escreve por último.

    **FATO ERRADO, SUBSTITUÍDO — 17/09/2026.** Esta passagem dizia que a rota
    nascia *"do mesmo jeito que já nascia com vibração balanceada e gatilho
    rígido"*. Medido: nenhum dos dois nasce assim. A vibração nasce
    ``policy=None`` — perfil SEM opinião, o default de ``RumbleConfig`` — e os
    gatilhos nascem ``TriggerConfig(mode="Off")``, os dois em
    ``TriggersConfig``. A rota do som é, até aqui, o ÚNICO campo com
    nascimento preparado.

    Que os outros dois passem a ter é decisão, de 16/09/2026: o botão de
    balanceado pré-setado em todo perfil sem configuração alterada, os
    gatilhos nascendo rígidos e os controles com tudo ativado por padrão.
    Isso é trabalho a fazer, não o estado de hoje — e escrever aqui que já
    era verdade custou a esta casa uma sessão de diagnóstico do lado errado.

    A rota não pode vir SOZINHA porque a seção inteira exige ``volume``: quem
    escreve o byte é o mesmo ``set_speaker_volume`` que escreve o volume, e é
    a mesma posse. Na janela isso já é verdade — o seletor de canal do card
    manda ``rota`` e ``volume`` juntos desde a cura de 04/08, justamente
    porque mandar a rota sem volume trancava o alto-falante em zero.

    LIMITE DECLARADO: a rota é a CAMADA 2 (o firmware). O estado "Todo o som
    do PC" da janela também mexe na CAMADA 1 (o *default sink* do PipeWire),
    que é um fato GLOBAL do sistema e não é campo de perfil — restaurá-lo na
    ativação é decisão de produto, não efeito colateral de trocar de janela.
    """

    model_config = ConfigDict(extra="forbid")

    volume: int = Field(ge=0, le=255)
    muted: bool = False
    rota: int | None = Field(default=None, ge=0, le=3)
    fonte: Literal["mix", "sfx"] | None = None
    volume_padrao: bool | None = None

    @model_validator(mode="before")
    @classmethod
    def _volume_e_obrigatorio(cls, data: Any) -> Any:
        """Mensagem que EXPLICA a armadilha 1 em vez do "field required" cru."""
        if isinstance(data, dict) and "volume" not in data:
            raise ValueError(
                "speaker: 'volume' é obrigatório (0-255). Um perfil com "
                "'muted' e sem 'volume' faria a ativação mandar volume ZERO "
                "e tomar a posse do alto-falante — e o próprio mudo não "
                "conseguiria soltá-lo (SOM-02, armadilhas 1 e 2)."
            )
        return data

    @model_serializer(mode="wrap")
    def _rota_sem_opiniao_nao_vai_para_o_disco(
        self, handler: SerializerFunctionWrapHandler
    ) -> Any:
        """Sem opinião de rota, a chave nem aparece no arquivo.

        Não é faxina de estética: ``extra="forbid"`` faz um hefesto ANTIGO
        RECUSAR o perfil inteiro ao ver uma chave que ele não conhece. Gravar
        ``"rota": null`` em todo perfil salvo transformaria "voltar uma versão"
        em "todos os perfis com som quebrados" — e daemon velho com janela nova
        é combinação real nesta casa. Omitindo o campo quando ninguém opinou,
        o perfil do usuário continua idêntico ao que era, byte a byte, e só quem de
        fato escolheu um canal carrega a chave nova.
        """
        dados = handler(self)
        if not isinstance(dados, dict):
            return dados
        for sem_opiniao in ("rota", "fonte", "volume_padrao"):
            if dados.get(sem_opiniao) is None:
                dados.pop(sem_opiniao, None)
        return dados


class ProfileModeConfig(BaseModel):
    """Seção opcional de MODO do sistema por perfil (FEAT-PROFILE-MODE-01)."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["desktop", "gamepad", "native"]
    gamepad_flavor: MascaraDeGamepad | None = None
    caminho: Literal["dualsense", "xbox"] | None = None
    arranjo: Literal["navegacao", "point_and_click"] | None = None

    @model_serializer(mode="wrap")
    def _sem_caminho_a_chave_nem_aparece(
        self, handler: SerializerFunctionWrapHandler
    ) -> Any:
        """Perfil sem caminho nem arranjo escolhido sai do dump IDÊNTICO ao que era.

        O `arranjo` é o do `desktop` (D-2710-O-POINT-AND-CLICK-E-ESTILO-COM-A-TABELA-DA-06):
        quem o escreve é o estilo de jogo; sem ele, vale o arranjo da sessão.
        """
        dados = handler(self)
        if isinstance(dados, dict):
            for sem_escolha in ("caminho", "arranjo"):
                if dados.get(sem_escolha) is None:
                    dados.pop(sem_escolha, None)
        return dados


CONFIRMADA_POR_GESTO: Literal["gesto"] = "gesto"
CONFIRMADA_POR_SILENCIO: Literal["silencio"] = "silencio"
CONFIRMADA_POR_ESCOLHA: Literal["escolha_do_usuario"] = "escolha_do_usuario"


def _agora_em_iso() -> str:
    """Instante atual em ISO-8601, segundo a segundo, com fuso."""
    from datetime import datetime

    return datetime.now().astimezone().isoformat(timespec="seconds")


class PonteConfirmada(BaseModel):
    """O CARIMBO: esta ponte foi confirmada NESTE jogo, e quando.

    PONTE-CONFIRMADA-01 (19/08/2026). O perfil já guardava a ponte — a ponte é a
    tupla ``(mode.kind, mode.gamepad_flavor, está na allowlist do Steam
    Input)``, com as duas primeiras em ``mode`` e a terceira no
    ``steam_input_apps.txt``. O que faltava não é vocabulário novo: é a resposta
    da pergunta que decide tudo — **"esta combinação foi CONFIRMADA aqui, ou é
    só o que estava no arquivo quando ninguém sabia?"**.

    Sem essa distinção o produto não separa "nunca tentei" de "tentei e
    funciona", e uma escada que tenta as pontes em ordem **nunca para**: a escada
    rodaria de novo em todo jogo, a cada abertura, arrancando o controle da mão
    do usuário a cada degrau (R-04, medido em 23/07 — recriar o vpad com o jogo aberto
    tira o controle do jogo).

    POR QUE A TUPLA SE REPETE AQUI, em vez de o carimbo ser um simples
    ``confirmado: true`` sobre o ``mode``. Porque as duas coisas divergem, e a
    divergência é o fato mais útil que este campo produz: o campo troca a máscara
    na aba Início, ou tira o jogo da lista de exceções, e o ``mode`` do arquivo
    passa a ser OUTRA ponte — a que foi confirmada continua sendo a de antes.
    Um booleano em cima do ``mode`` seria apagado por essa troca sem que
    ninguém notasse, e o produto voltaria a "não sei" logo depois de saber.
    Guardando a tupla inteira, o produto sabe as duas coisas e pode dizer qual
    é qual (é o que o ``prontuario_dos_jogos`` faz com a tupla).

    ADITIVO, sem bump de versão — mesmo caminho do ``mouse``, do ``mic``, do
    ``speaker`` e do ``mode``: perfil antigo, SEM o campo, carrega e vale.
    ``None`` aqui significa exatamente **"ainda não sei"**, e é isso que os 18
    perfis do disco do usuário passam a dizer. Um perfil que já traz
    ``gamepad_flavor="dualsense"`` NÃO vira confirmado por existir: nenhuma
    migração escreve este campo, e o portão
    ``test_ponte_confirmada_01`` reprova quem tentar.

    A serialização OMITE o campo quando ``None`` (ver o serializador do
    ``Profile``), pela mesma razão medida do ``rota``/``controllers``:
    ``extra="forbid"`` faz um hefesto ANTIGO recusar o perfil inteiro ao ver
    uma chave que não conhece, e gravar ``"ponte": null`` em todo save
    transformaria "voltar uma versão" em "todos os perfis quebrados".
    """

    model_config = ConfigDict(extra="forbid")

    kind: Literal["desktop", "gamepad", "native"]
    gamepad_flavor: MascaraDeGamepad | None = None
    steam_input: bool = False
    confirmada_em: str = Field(default_factory=_agora_em_iso)
    confirmada_por: Literal["gesto", "silencio", "escolha_do_usuario"] = (
        CONFIRMADA_POR_GESTO
    )

    @field_validator("confirmada_por", mode="before")
    @classmethod
    def _o_carimbo_antigo_le_se_com_o_nome_novo(cls, value: object) -> object:
        """O carimbo gravado antes de 30/10/2026 vale como o de hoje; o loader o regrava."""
        from hefesto_dualsense4unix.utils.nomes_gravados import (
            CARIMBO_DA_ESCOLHA,
            CARIMBO_DA_ESCOLHA_ANTIGO,
        )

        return CARIMBO_DA_ESCOLHA if value == CARIMBO_DA_ESCOLHA_ANTIGO else value

    @field_validator("confirmada_em")
    @classmethod
    def _e_uma_data_de_verdade(cls, value: str) -> str:
        """Data ilegível é pior que data ausente, porque PARECE conhecimento."""
        from datetime import datetime

        try:
            datetime.fromisoformat(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"ponte.confirmada_em não é uma data ISO-8601: {value!r} "
                "(ex.: '2026-08-19T21:30:00-03:00')"
            ) from exc
        return value

    @model_validator(mode="after")
    def _mascara_so_existe_com_gamepad(self) -> PonteConfirmada:
        """Máscara sem gamepad virtual é uma ponte que não existe."""
        if self.gamepad_flavor is not None and self.kind != "gamepad":
            raise ValueError(
                "ponte.gamepad_flavor só vale com kind='gamepad' "
                f"(kind={self.kind!r}): sem o gamepad virtual não há máscara "
                "para o jogo ver"
            )
        return self

    def mesma_ponte(
        self,
        mode: ProfileModeConfig | None,
        *,
        na_allowlist: bool,
    ) -> bool:
        """A ponte de HOJE é a que foi confirmada?"""
        if mode is None:
            return False
        return (
            self.kind == mode.kind
            and self.gamepad_flavor == (mode.gamepad_flavor if mode.kind == "gamepad" else None)
            and self.steam_input is bool(na_allowlist)
        )


MOTOR_PCT_PADRAO = 100

MOTOR_PCT_MAX = 100


def pcts_dos_motores(rumble: ControllerRumbleOverride | None) -> tuple[int, int]:
    """``(forte_pct, fraco_pct)`` desta peça — ``(100, 100)`` sem opinião."""
    if rumble is None:
        return (MOTOR_PCT_PADRAO, MOTOR_PCT_PADRAO)
    forte = rumble.motor_forte_pct
    fraco = rumble.motor_fraco_pct
    return (
        MOTOR_PCT_PADRAO if forte is None else int(forte),
        MOTOR_PCT_PADRAO if fraco is None else int(fraco),
    )


def motores_dos_controles(
    controllers: dict[str, ControllerOverrides] | None,
) -> dict[str, tuple[int, int]]:
    """``{uniq: (forte_pct, fraco_pct)}`` do perfil — só quem TEM opinião."""
    fora: dict[str, tuple[int, int]] = {}
    for uniq, cfg in (controllers or {}).items():
        rumble = getattr(cfg, "rumble", None)
        if rumble is None:
            continue
        campos = rumble.model_fields_set
        if "motor_forte_pct" not in campos and "motor_fraco_pct" not in campos:
            continue
        par = pcts_dos_motores(rumble)
        if par == (MOTOR_PCT_PADRAO, MOTOR_PCT_PADRAO):
            continue
        fora[uniq] = par
    return fora


def politicas_dos_controles(
    controllers: dict[str, ControllerOverrides] | None,
) -> dict[str, str]:
    """``{uniq: policy}`` de toda peça do perfil que ESCOLHEU o degrau da força."""
    fora: dict[str, str] = {}
    for uniq, cfg in (controllers or {}).items():
        rumble = getattr(cfg, "rumble", None)
        if rumble is None or "policy" not in rumble.model_fields_set:
            continue
        if rumble.policy is not None:
            fora[uniq] = rumble.policy
    return fora


class ControllerRumbleOverride(BaseModel):
    """A INTENSIDADE da vibração de UMA unidade física (POR-UNIDADE-01, 10/08)."""

    model_config = ConfigDict(extra="forbid")

    policy: Literal["economia", "balanceado", "max", "custom"] | None = None
    custom_mult: float | None = None

    motor_forte_pct: int | None = None

    motor_fraco_pct: int | None = None

    haptica: int | None = None

    efeito_haptico: str | None = None

    @field_validator("efeito_haptico")
    @classmethod
    def _efeito_haptico_legivel(cls, value: str | None) -> str | None:
        return value if isinstance(value, str) and value in FORMAS_DE_HAPTICA else None

    efeito_imersao: str | None = None

    @field_validator("efeito_imersao")
    @classmethod
    def _efeito_imersao_legivel(cls, value: str | None) -> str | None:
        return value if isinstance(value, str) and value in ESCOLHAS_DE_IMERSAO else None

    meus_toques: ProfileMeusToquesConfig | None = None

    @model_serializer(mode="wrap")
    def _o_que_ninguem_escreveu_nao_vai_ao_disco(
        self, handler: SerializerFunctionWrapHandler
    ) -> Any:
        """O que ninguém escreveu (``haptica``, os dois efeitos e os toques) não vai ao arquivo."""
        dados = handler(self)
        if isinstance(dados, dict):
            if "haptica" not in self.model_fields_set:
                dados.pop("haptica", None)
            for campo in ("efeito_haptico", "efeito_imersao", "meus_toques"):
                if getattr(self, campo) is None:
                    dados.pop(campo, None)
        return dados

    @model_validator(mode="before")
    @classmethod
    def _a_haptica_de_0_a_200_vira_de_0_a_100(cls, data: Any) -> Any:
        """A chave velha ``haptica_pct`` (0 a 200) vira ``haptica`` (0 a 100), com o mesmo fator.

        O-SENSOR-HAPTICO-PARA-EM-100-COMO-OS-MOTORES-01 (27/10/2026): o 100 novo é o fator
        ``HAPTICA_FATOR_MAX`` (2,0) que o 200 dava. A chave nova é a marca, e o que já a tem não
        se converte de novo. As duas juntas são recusadas: um pedido no número novo com o nome
        velho seria dividido por 2 calado.
        """
        if not isinstance(data, dict) or "haptica_pct" not in data:
            return data
        if "haptica" in data:
            raise ValueError(
                "controllers[...].rumble: 'haptica_pct' (0 a 200) e 'haptica' (0 a 100) no "
                "mesmo documento — a chave velha só vale sozinha, e vira 'haptica' pela metade."
            )
        dados = dict(data)
        velho = dados.pop("haptica_pct")
        numero = isinstance(velho, (int, float)) and not isinstance(velho, bool)
        dados["haptica"] = round(velho / 2) if numero else velho
        return dados

    @model_validator(mode="before")
    @classmethod
    def _auto_nao_e_por_unidade(cls, data: Any) -> Any:
        """Mensagem que EXPLICA a recusa do ``auto`` em vez do literal cru."""
        if isinstance(data, dict) and data.get("policy") == "auto":
            raise ValueError(
                "controllers[...].rumble: 'auto' não vale por unidade — ele "
                "escala pela BATERIA, e quem a lê é o controle PRIMÁRIO "
                "(core.rumble._effective_mult). Guardar 'auto' aqui faria as "
                "duas peças escalarem pela bateria da mesma. Use 'economia', "
                "'balanceado', 'max' ou 'custom'; o 'auto' continua valendo "
                "na seção GLOBAL do perfil."
            )
        return data

    @model_validator(mode="after")
    def _validate_custom_mult(self) -> ControllerRumbleOverride:
        """MESMA regra do ``RumbleConfig`` — a borda recusa o par incoerente."""
        _conferir_custom_mult(self.policy, self.custom_mult)
        return self

    @model_validator(mode="after")
    def _validate_barras_de_motor(self) -> ControllerRumbleOverride:
        """A faixa das barras é 0-100, e a recusa EXPLICA por que não passa de 100."""
        for nome, valor in (
            ("motor_forte_pct", self.motor_forte_pct),
            ("motor_fraco_pct", self.motor_fraco_pct),
        ):
            if valor is None:
                continue
            if not (0 <= valor <= MOTOR_PCT_MAX):
                raise ValueError(
                    f"controllers[...].rumble.{nome} fora de [0, "
                    f"{MOTOR_PCT_MAX}]: {valor}. A barra é o SEGUNDO fator — "
                    f"multiplica o degrau da coluna (Máximo = 150%, "
                    f"'custom' até {int(RUMBLE_CUSTOM_MULT_MAX * 100)}%), e "
                    f"quem amplifica é o degrau. Uma barra acima de "
                    f"{MOTOR_PCT_MAX} daria à mesma peça duas portas para o "
                    f"mesmo estouro."
                )
        return self

    @model_validator(mode="after")
    def _validate_haptica(self) -> ControllerRumbleOverride:
        """A faixa da háptica é 0-``HAPTICA_PCT_MAX``, recusada na borda."""
        valor = self.haptica
        if valor is not None and not (0 <= valor <= HAPTICA_PCT_MAX):
            raise ValueError(
                f"controllers[...].rumble.haptica fora de [0, "
                f"{HAPTICA_PCT_MAX}]: {valor}. O {HAPTICA_PCT_MAX} já é o fator "
                f"{HAPTICA_FATOR_MAX:g}, o mais forte que a háptica alcança."
            )
        return self


class ControllerMicOverride(BaseModel):
    """O MICROFONE de UMA unidade física (MIC-QUINTO-AJUSTE-01, 03/09/2026).

    Decisão, 03/09/2026 — o microfone vira o QUINTO ajuste por controle:
    é o `Virtual` que faz o mic soar igual no cabo e no rádio, ou seja, é o
    ajuste que faz o CANAL daquele controle funcionar; e com
    ``CANAL-POR-CONTROLE-01``, em que cada um dos quatro controles tem
    canal de entrada próprio,
    um controle no cabo e outro no rádio precisam poder ter tratamentos
    diferentes.

    Subconjunto DELIBERADO de ``ProfileMicConfig``, no molde exato do
    ``ControllerRumbleOverride``: entra o campo cujo caminho por unidade EXISTE
    HOJE, e os outros dois ficam de fora com a medição escrita. A ordem não se
    inverte — **campo que grava e ninguém lê é pior que campo nenhum**: ele faz
    a coluna "Ajuste próprio" da aba Perfis acender sobre um valor que nada
    aplica. Há régua exaustiva nos dois sentidos
    (``tests/unit/test_perfil_por_controle_o_campo_espera_o_caminho.py``).

    O QUE ENTRA — ``muted``, e a escada inteira já carrega o endereço
    -----------------------------------------------------------------
    ``manager.apply_controller_mics`` → ``apply_mic(uniq=…)`` →
    ``lifecycle.apply_profile_mic(uniq=…)`` →
    ``set_microphone_mute(muted, uniq=…)`` → ``_handle_for(uniq)``, que casa o
    MAC normalizado com o handle daquela peça
    (``core/backend_pydualsense.py:4130``). O alvo está no parâmetro em todo
    degrau, e é o que separa *"guardei"* de *"chegou ao aparelho"*.

    **DESDE A O-MUDO-E-DO-CONTROLE-01 O PERFIL NÃO LEVA O MUDO**, nem o da
    peça: ele é do controle e mora no ``maquina.json``
    (``controles[k].microfone_mudo``). A escada acima, de ``apply_mic`` para
    baixo, continua sendo o caminho, mas quem a sobe com o mudo é só o replug
    (``ProfileManager.reapply_mic_on_connect``), com o valor do DONO no lugar
    deste campo; ativação de perfil nenhuma o aplica, e a guarda mora em
    ``ProfileManager.apply_mic``, reusado VERBATIM — não há segunda cópia da
    regra aqui.

    O SEGUNDO QUE ENTROU — ``volume``, e ele tem DOIS DEGRAUS
    ---------------------------------------------------------
    **FATO SUBSTITUÍDO EM 03/09/2026, e completado em 09/09.** Esta seção
    listava o ``volume`` entre os campos DE FORA, primeiro porque o applier
    *"não chamava"* a primitiva por peça (falso desde 03/09 pela manhã) e
    depois porque faltava a palavra de produto. As duas coisas caíram: o usuário mandou
    abrir (*"manda a ver em tudo que falta por favor"*), o campo existe logo
    abaixo, e ``Daemon.apply_profile_mic`` resolve a fonte com
    ``audio_control.fonte_de_captura_do_uniq(uniq)`` quando há ``uniq`` — **sem
    queda** para a rota global, que mandaria o ganho ao microfone do vizinho.
    Manter a recusa escrita aqui ao lado de um campo aberto obrigaria a próxima
    pessoa a escolher entre duas afirmações da mesma classe.

    E desde 09/09/2026 o campo chega ao APARELHO, não só à fonte do sistema:
    ``set_microphone_volume`` escreve o ``common[6]`` daquele controle
    (MIC-VOLUME-02, decisão de produto ``D-0909-O-VOLUME-DO-MIC-LIGA-O-BYTE-DO-
    APARELHO``, depois de o ensaio medir o byte obedecendo no cabo —
    ``docs/data/ensaios.csv``, ``folha-mic-volume-o-byte-age-cabo-0909``). Um
    campo, dois degraus, e os dois por ``uniq``.

    O QUE FICA DE FORA, e cada um por uma MEDIÇÃO
    ----------------------------------------------
    - ``button_toggles_system``. O interruptor é UM por máquina:
      ``hotkey.mic_button_loop`` lê ``daemon.config.mic_button_toggles_system``
      (``daemon/subsystems/hotkey.py:1035``) e não consulta ``uniq`` nenhum.
      Guardá-lo por peça faria quatro controles gravarem quatro opiniões sobre
      um interruptor só.

    A recusa é na BORDA do esquema, e não no applier, pela mesma razão do
    ``custom_mult`` do rumble e do ``auto`` por unidade: o arquivo inválido
    morre no load, com mensagem que EXPLICA, em vez de virar comportamento
    errado silencioso meses depois. ``extra="forbid"`` faz a recusa; os dois
    validadores abaixo trocam o ``extra_forbidden`` cru pela razão.

    Campo não escrito = sem opinião: o merge POR CAMPO herda o global do
    perfil, exatamente como em ``leds``/``triggers``/``rumble``/``speaker``.
    ``None`` continua sendo silêncio, e perfil antigo sem a seção carrega e
    vale.
    """

    model_config = ConfigDict(extra="forbid")

    muted: bool | None = None

    volume: int | None = Field(default=None, ge=0, le=100)

    gain: int | None = Field(default=None, ge=0, le=100)

    @model_validator(mode="before")
    @classmethod
    def _o_que_ainda_nao_tem_caminho_por_peca(cls, data: Any) -> Any:
        """Mensagem que EXPLICA a recusa em vez do ``extra_forbidden`` cru."""
        if not isinstance(data, dict):
            return data
        if "button_toggles_system" in data:
            raise ValueError(
                "controllers[...].mic: 'button_toggles_system' é UM por "
                "MÁQUINA — quem o lê é `hotkey.mic_button_loop`, em "
                "`daemon.config.mic_button_toggles_system`, sem consultar "
                "`uniq` nenhum. Guardá-lo por peça faria quatro controles "
                "gravarem quatro opiniões sobre um interruptor só. Ele "
                "continua valendo na seção GLOBAL `mic` do perfil."
            )
        return data


class ControllerSensoresOverride(BaseModel):
    """Giroscópio e acelerômetro DESTA peça — ligados ou desligados.

    SENSOR-DE-VERDADE-01 (04/09/2026). Decisão de produto, depois de se recomendar a
    saída barata (virar leitura, um selo "no ar / parado", zero linha nova):

        o sensor funciona de verdade, os dois, independentes do modo e da
        máscara.

    **DOIS campos e não um**, porque a decisão foi pelos dois, cada um por si —
    e porque o caminho do report sabe separá-los: giroscópio e acelerômetro
    viajam na mesma janela de 25 bytes, em faixas distintas
    (``core/virtual_motion.FAIXA_GIROSCOPIO`` / ``FAIXA_ACELEROMETRO``), e
    zerar meia faixa desliga um sem tocar no outro.

    ``None`` = sem opinião, e sem opinião é LIGADO — ``D-AUDIO-E-GIRO-NASCEM-
    LIGADOS`` (25/08/2026) diz que giroscópio nasce ligado em todo jogo. Um
    perfil que não pediu nada não pode desligar o sensor do usuário por omissão.

    POR QUE O CAMPO PODE EXISTIR AGORA, e não podia até ontem
    ---------------------------------------------------------
    Porque o caminho por unidade nasceu ANTES do campo, que é a ordem que esta
    classe cobra de si mesma: ``sensor.set`` no IPC, o registro por ``uniq``
    (``core/virtual_motion.REGISTRO``), o filtro na janela que o vpad entrega
    ao jogo e o ``EVIOCGRAB`` no nó "Motion Sensors" pelo ``SensorHub``. Quem
    lê este campo por peça é ``manager.apply_controller_sensores``.

    O QUE O CAMPO **NÃO** ALCANÇA, e está escrito porque medir é o trabalho
    ------------------------------------------------------------------------
    Em **Modo Nativo** o jogo lê o giro pelo ``hidraw`` do controle FÍSICO
    (medido em 04/09/2026 com SDL 2.30: ``tem_giro=true``, 192 amostras
    distintas em 2 s, com o SDL abrindo ``/dev/hidraw4``), e ali o daemon não
    está no caminho — o kernel entrega o report direto. Não há byte a zerar, e
    o DualSense não tem comando de firmware que desligue a IMU
    (``docs/data/mapa-controles.csv``, ``movimento.imu.ligar`` =
    ``existe=nao-tem``). O que sobra em Nativo é o braço evdev, que alcança
    quem lê o nó — e a resposta do ``sensor.set`` diz isso em vez de mentir
    "aplicado".
    """

    model_config = ConfigDict(extra="forbid")

    giroscopio: bool | None = None

    acelerometro: bool | None = None

    touchpad: Literal["ligado", "desligado"] = "ligado"


class ControllerOverrides(BaseModel):
    """Overrides POR CONTROLE dentro do perfil (PERFIL-02, 2026-07-16).

    Campo ``None`` = sem opinião: o controle herda a seção GLOBAL (merge POR CAMPO, PERFIL-01). O
    campo só entra quando o consumidor por ``uniq`` já existe
    (``test_perfil_por_controle_o_campo_espera_o_caminho.py``). O ``mode`` é da SESSÃO e vale para
    todos os controles (D-2710-O-MODO-E-UM-SO-PARA-TODOS-OS-CONTROLES): a ``mascara`` por controle
    saiu, e a chave que um perfil antigo ainda traz é levada ao ``mode`` pelo
    :meth:`Profile._a_mascara_de_cada_controle_vira_o_modo`. SÃO DEZ, e a tela oferece doze: o
    que falta está na seção «ControllerOverrides» de ``docs/research/o-porque-dos-modulos.md``.
    """

    model_config = ConfigDict(extra="forbid")

    leds: LedsConfig | None = None
    triggers: TriggersConfig | None = None
    rumble: ControllerRumbleOverride | None = None
    speaker: ProfileSpeakerConfig | None = None
    mic: ControllerMicOverride | None = None
    sensores: ControllerSensoresOverride | None = None
    movimento: ProfileMovimentoConfig | None = None
    ativacao: ProfileAtivacaoConfig | None = None
    analogicos: ProfileAnalogicosConfig | None = None
    remapeamento: dict[str, str] | None = None

    @model_validator(mode="before")
    @classmethod
    def _a_mascara_de_antes_cai(cls, data: Any) -> Any:
        """A chave ``mascara`` de um perfil antigo cai: o modo único mora no ``mode`` do perfil."""
        if isinstance(data, dict) and "mascara" in data:
            return {k: v for k, v in data.items() if k != "mascara"}
        return data

    @field_validator("remapeamento")
    @classmethod
    def _validate_remapeamento(
        cls, value: dict[str, str] | None
    ) -> dict[str, str] | None:
        """A troca que o produto sabe fazer nesta peça, limpa — ou a recusa nomeando."""
        if value is None:
            return None
        from hefesto_dualsense4unix.core.remapeamento_de_botao import resolver_da_peca

        return resolver_da_peca(value) or None

    @model_serializer(mode="wrap")
    def _sem_remapeamento_a_chave_nem_aparece(
        self, handler: SerializerFunctionWrapHandler
    ) -> Any:
        """Peça sem troca própria sai do dump IDÊNTICO ao que era."""
        dados = handler(self)
        if isinstance(dados, dict) and dados.get("remapeamento") is None:
            dados.pop("remapeamento", None)
        return dados


_KEY_BINDING_TOKEN_RE = re.compile(r"^(KEY_[A-Z0-9_]+|__[A-Z_]+__)$")


_TECLA_RE = re.compile(r"^KEY_[A-Z0-9_]+$")


def _e_combinacao_de_teclas(acao: str) -> bool:
    """`KEY_W` ou `KEY_LEFTCTRL+KEY_W`: toda parte é uma tecla que o teclado virtual digita.

    É a tecla que a tela «Mapa do controle» grava num botão: a lista de `ACOES` tem as doze
    comuns, e a pessoa pode querer qualquer outra das que o dispositivo sabe emitir
    (`SUPPORTED_KEYS`). A tecla que ele não emite continua recusada, para o botão não gravar
    uma ação que o motor deixaria calada.
    """
    partes = acao.split("+")
    if not partes or not all(_TECLA_RE.match(x) for x in partes):
        return False
    return all(_tecla_que_o_no_emite(x) for x in partes)


def _tecla_que_o_no_emite(nome: str) -> bool:
    """A tecla está entre as que o nó do teclado virtual tem; sem o módulo, vale o nome."""
    try:
        from hefesto_dualsense4unix.integrations.uinput_keyboard import tecla_aceita
    except Exception:
        return True
    return tecla_aceita(nome)


PRIORIDADE_MINIMA = 0
PRIORIDADE_MAXIMA = 200
VERSAO_DO_PERFIL = 1


_MARCAS_QUE_VIRARAM_ESTILO: frozenset[str] = frozenset({"visual_novel", "reservado"})


_MIGRACOES_JA_CONTADAS: dict[str, tuple[str, tuple[str, ...]]] = {}
_SONS_JA_DESCARTADOS: set[tuple[str, tuple[str, ...]]] = set()


def _contar_o_som_descartado(perfil: str, controles: tuple[str, ...]) -> None:
    """Uma linha por perfil e alvo, e não uma a cada carga do mesmo arquivo."""
    if (perfil, controles) in _SONS_JA_DESCARTADOS:
        return
    _SONS_JA_DESCARTADOS.add((perfil, controles))
    if controles:
        get_logger(__name__).warning(
            "speaker_sem_volume_descartado", perfil=perfil, controles=list(controles))
    else:
        get_logger(__name__).warning("speaker_sem_volume_descartado", perfil=perfil)


def _som_sem_volume(speaker: object) -> bool:
    return isinstance(speaker, dict) and "volume" not in speaker


def _as_mascaras_dos_controles(controles: dict[Any, Any], caminho: object) -> list[str]:
    """O que o jogo via de cada controle que declarava máscara, na ordem do perfil."""
    from hefesto_dualsense4unix.integrations.virtual_pad import modo_do_par, normalizar_modo

    achadas: list[str] = []
    for cfg in controles.values():
        if not isinstance(cfg, dict):
            continue
        mascara = normalizar_modo(cfg.get("mascara"))
        if mascara is not None:
            achadas.append(modo_do_par(caminho, mascara))
    return achadas


def _a_mascara_que_fica(mascaras: list[str], caminho: object) -> str:
    """A máscara que vira o modo único: a regra de desempate da migração, num lugar só."""
    distintas = list(dict.fromkeys(mascaras))
    if len(distintas) == 1:
        return distintas[0]
    if isinstance(caminho, str) and caminho.strip().lower() in distintas:
        return caminho.strip().lower()
    contagem = {m: mascaras.count(m) for m in distintas}
    maior = max(contagem.values())
    return next(m for m in distintas if contagem[m] == maior)


CHAVE_DO_COMANDO_NO_ARQUIVO: Final = "evento_comando"

PREFIXO_DO_JOGADOR_NO_ARQUIVO: Final = "02fe0000000"
CHAVES_QUE_NAO_VIAJAM_NO_ARQUIVO: Final = (
    CHAVE_DO_COMANDO_NO_ARQUIVO, "ponte", "criado_em", "modificado_em")


def chave_do_jogador(numero: int) -> str:
    """A chave de `controllers` que o arquivo de compartilhar usa no lugar do endereço."""
    return f"{PREFIXO_DO_JOGADOR_NO_ARQUIVO}{numero}"


def jogador_da_chave(chave: str) -> int | None:
    """O jogador (1 a 4) de uma chave de :func:`chave_do_jogador`; `None` para qualquer outra."""
    if len(chave) == 12 and chave.startswith(PREFIXO_DO_JOGADOR_NO_ARQUIVO) and chave[-1] in "1234":
        return int(chave[-1])
    return None


def perfil_para_compartilhar(
    dados: Mapping[str, Any], jogadores: Mapping[str, int] | None = None
) -> dict[str, Any]:
    """Os dados de um perfil como vão a outra pessoa: sem o endereço dos controles.

    Dono único da limpeza (o Exportar «para compartilhar»). Saem o «Meu comando», a `ponte` e os
    carimbos. Cada seção de `controllers` vai à chave do jogador (:func:`chave_do_jogador`) do
    número que `jogadores` (endereço → número) lhe dá; as sem número ocupam, na ordem do arquivo,
    os jogadores de 1 a 4 que sobraram, e o resto sai. Não toca em `dados`.
    """
    import copy

    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    saida = {k: copy.deepcopy(v) for k, v in dados.items()
             if k not in CHAVES_QUE_NAO_VIAJAM_NO_ARQUIVO and k != "controllers"}
    controles = dados.get("controllers")
    if not isinstance(controles, Mapping) or not controles:
        return saida
    numeros = jogadores or {}
    por_jogador: dict[int, Any] = {}
    sem_numero: list[Any] = []
    for chave, secao in controles.items():
        mac = norm_mac(str(chave)) or ""
        n = numeros.get(mac) or jogador_da_chave(mac)
        if n is not None and 1 <= n <= 4 and n not in por_jogador:
            por_jogador[n] = secao
        else:
            sem_numero.append(secao)
    livres = [n for n in (1, 2, 3, 4) if n not in por_jogador]
    for n, secao in zip(livres, sem_numero, strict=False):
        por_jogador[n] = secao
    saida["controllers"] = {chave_do_jogador(n): copy.deepcopy(por_jogador[n])
                            for n in sorted(por_jogador)}
    return saida


def controles_de_fora_nos_daqui(
    controles: Mapping[str, Any],
    daqui: Sequence[str],
    jogadores: Mapping[str, int] | None = None,
    conhecidos: Collection[str] = (),
) -> tuple[dict[str, Any], int, int]:
    """As seções por controle de um arquivo de fora, levadas aos controles desta máquina.

    `daqui`: os endereços dos ligados, na ordem do jogador; `jogadores`: o número de cada um (sem
    ele, a posição); `conhecidos`: os que esta máquina já viu. A seção de ligado ou conhecido fica;
    a do jogador N vai ao controle daqui do jogador N; as outras, ao primeiro daqui ainda sem
    seção, e o resto sai. Devolve `(seções, quantas foram, quantas saíram)`.
    """
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    numeros = jogadores or {}
    numero_de = {mac: numeros.get(mac) or i for i, mac in enumerate(daqui, start=1)}
    ficam = set(daqui) | set(conhecidos)
    secoes = [(norm_mac(str(chave)) or "", secao) for chave, secao in controles.items()]
    levadas = {mac: secao for mac, secao in secoes
               if jogador_da_chave(mac) is None and mac in ficam}
    sobra: list[Any] = []
    for mac, secao in secoes:
        jogador = jogador_da_chave(mac)
        if jogador is None and mac in levadas:
            continue
        alvo = next((m for m in daqui if numero_de[m] == jogador and m not in levadas), None)
        if jogador is not None and alvo is not None:
            levadas[alvo] = secao
        else:
            sobra.append(secao)
    livres = [mac for mac in daqui if mac not in levadas]
    for secao, mac in zip(sobra, livres, strict=False):
        levadas[mac] = secao
    saiu = max(0, len(sobra) - len(livres))
    return levadas, len(controles) - saiu, saiu


FRASE_DA_COMUNIDADE_SEM_OBJETO: Final = "O perfil da comunidade precisa ser um objeto"
FRASE_DA_COMUNIDADE_COM_COMANDO: Final = "O perfil da comunidade não pode trazer comando para rodar"
FRASE_DA_COMUNIDADE_COM_ENDERECO: Final = (
    "O perfil da comunidade não pode trazer o endereço de um controle"
)
FRASE_DA_COMUNIDADE_SEM_JOGO: Final = "O perfil da comunidade precisa ser de um único jogo da Steam"
FRASE_DA_COMUNIDADE_ILEGIVEL: Final = "O perfil da comunidade não é um perfil que esta versão leia"

_ENDERECO_COM_SEPARADOR: Final = re.compile(
    r"(?<![0-9a-f])(?:[0-9a-f]{2}[:_.\-]){5}[0-9a-f]{2}(?![0-9a-f])", re.I
)
_ENDERECO_JUNTO: Final = re.compile(r'"([0-9a-f]{12})"', re.I)


def _a_comunidade_traz_endereco(dados: Mapping[str, Any]) -> bool:
    """O texto traz endereço de controle em chave ou valor; a chave do jogador não conta.

    A chave de `controllers` se lê como o esquema a lê (`norm_mac`, qualquer grafia).
    """
    import json

    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    controles = dados.get("controllers")
    if isinstance(controles, Mapping):
        for chave in controles:
            mac = norm_mac(str(chave)) or ""
            if len(mac) == 12 and jogador_da_chave(mac) is None:
                return True
    texto = json.dumps(dados, ensure_ascii=False, default=str)
    if _ENDERECO_COM_SEPARADOR.search(texto):
        return True
    return any(jogador_da_chave(achado.lower()) is None
               for achado in _ENDERECO_JUNTO.findall(texto))


def appid_do_perfil_da_comunidade(dados: Mapping[str, Any]) -> str | None:
    """O appid de um `match` que é UMA `window_class` `steam_app_<id>`, sem título nem processo."""
    match = dados.get("match")
    if not isinstance(match, Mapping) or match.get("type") != "criteria":
        return None
    if match.get("window_title_regex") or match.get("process_name"):
        return None
    classes = match.get("window_class")
    if not isinstance(classes, list) or len(classes) != 1:
        return None
    appid = steam_appid_from_wm_class(classes[0])
    return None if appid is None else str(appid)


def recusa_do_perfil_da_comunidade(dados: object) -> str | None:
    """Por que o perfil de fora não entra, em uma frase que não repete o recusado; `None` se entra.

    D-3011-O-PERFIL-DE-FORA-NUNCA-LEVA-ENDERECO-NEM-COMANDO.
    """
    if not isinstance(dados, Mapping):
        return FRASE_DA_COMUNIDADE_SEM_OBJETO
    if CHAVE_DO_COMANDO_NO_ARQUIVO in dados:
        return FRASE_DA_COMUNIDADE_COM_COMANDO
    if _a_comunidade_traz_endereco(dados):
        return FRASE_DA_COMUNIDADE_COM_ENDERECO
    if appid_do_perfil_da_comunidade(dados) is None:
        return FRASE_DA_COMUNIDADE_SEM_JOGO
    try:
        Profile.model_validate(dict(dados))
    except ValueError:
        return FRASE_DA_COMUNIDADE_ILEGIVEL
    return None


def ponte_da_comunidade(dados: Mapping[str, Any]) -> PonteConfirmada | None:
    """A `ponte` do perfil de fora; `None` quando não traz ou não se lê."""
    bruta = dados.get("ponte")
    if not isinstance(bruta, Mapping):
        return None
    try:
        return PonteConfirmada.model_validate(dict(bruta))
    except ValueError as exc:
        get_logger(__name__).debug("ponte_da_comunidade_ilegivel", err=str(exc)[:120])
        return None


FRASE_DO_NOME_VAZIO: Final = "O nome não pode ficar vazio"
FRASE_DO_NOME_COM_BARRA: Final = "O nome não pode ter barra nem dois pontos seguidos"
FRASE_DO_NOME_SEM_SLUG: Final = "O nome precisa de letra ou número"


def recusa_do_nome_do_perfil(nome: str) -> str | None:
    """Por que `nome` não serve como `Profile.name`, em uma frase; `None` quando serve.

    O dono único de «este nome serve?»: o validador do `Profile` levanta esta frase, e a aba
    Perfis a pergunta antes de gravar (o `model_copy` não roda o validador).
    """
    if not nome or not nome.strip():
        return FRASE_DO_NOME_VAZIO
    if "/" in nome or ".." in nome or os.sep in nome:
        return FRASE_DO_NOME_COM_BARRA
    from hefesto_dualsense4unix.profiles.slug import slugify

    try:
        slugify(nome)
    except ValueError:
        return FRASE_DO_NOME_SEM_SLUG
    return None


class Profile(BaseModel):
    """Perfil v1 (ADR-005)."""

    model_config = ConfigDict(extra="forbid")

    name: str
    version: Literal[1] = 1
    match: Match = Field(discriminator="type")
    priority: int = Field(default=0, ge=PRIORIDADE_MINIMA, le=PRIORIDADE_MAXIMA)
    triggers: TriggersConfig = Field(default_factory=TriggersConfig)
    leds: LedsConfig = Field(default_factory=LedsConfig)
    rumble: RumbleConfig = Field(default_factory=RumbleConfig)
    key_bindings: dict[str, list[str]] | None = None
    button_actions: dict[str, str] | None = None
    remapeamento: dict[str, str] | None = None
    movimento: ProfileMovimentoConfig | None = None
    ativacao: ProfileAtivacaoConfig | None = None
    analogicos: ProfileAnalogicosConfig | None = None
    cursor: ProfileCursorConfig | None = None
    mouse: ProfileMouseConfig | None = None
    teclado_emulado: bool | None = None
    teclado_so_no_jogo: bool | None = None
    teclado_sempre: bool | None = None
    tabela_no_jogo: bool | None = None
    mic: ProfileMicConfig | None = None
    speaker: ProfileSpeakerConfig | None = None
    mode: ProfileModeConfig | None = None
    meus_toques: ProfileMeusToquesConfig | None = None
    suppress_desktop_emulation: bool = False
    controllers: dict[str, ControllerOverrides] | None = None
    ponte: PonteConfirmada | None = None
    estilo: str | None = None
    controles_modo: ModoDaAba | None = None
    receita_do_tato: dict[str, Any] | None = None
    criado_em: str | None = None
    modificado_em: str | None = None
    alvo: AlvoDoPerfil | None = None
    evento: EventoDoPerfil | None = None
    nome_do_jogo: str | None = None
    escolhas_de_fabrica: dict[str, list[str]] | None = None

    @model_serializer(mode="wrap")
    def _sem_ponte_a_chave_nem_aparece(
        self, handler: SerializerFunctionWrapHandler
    ) -> Any:
        """Perfil sem ponte confirmada sai do dump IDÊNTICO ao que era."""
        dados = handler(self)
        if isinstance(dados, dict):
            for opcional in (
                "ponte", "remapeamento", "movimento", "estilo", "receita_do_tato",
                "ativacao",  # (noqa-acento)
                "analogicos",
                "cursor", "meus_toques",
                "controles_modo", "criado_em", "modificado_em",
                "alvo", "evento", "nome_do_jogo", "escolhas_de_fabrica",
            ):
                if dados.get(opcional) is None:
                    dados.pop(opcional, None)
        return dados

    @model_validator(mode="before")
    @classmethod
    def _o_comando_do_evento_nao_vem_do_arquivo(cls, data: Any) -> Any:
        """O «Meu comando» mora no computador (`maquina.comando_do_evento`), nunca no perfil.

        O arquivo que ainda o traz (gravado antes de 19/11/2026, ou vindo de outro computador)
        carrega sem ele; quem o leva ao computador, uma vez, é
        `loader.migrar_os_comandos_dos_eventos`.
        """
        if isinstance(data, dict) and CHAVE_DO_COMANDO_NO_ARQUIVO in data:
            return {k: v for k, v in data.items() if k != CHAVE_DO_COMANDO_NO_ARQUIVO}
        return data

    @model_validator(mode="before")
    @classmethod
    def _o_som_sem_volume_cai_na_carga(cls, data: Any) -> Any:
        """O ``speaker`` sem ``volume`` (o gesto de rota de antes da cura) cai; o perfil carrega."""
        if not isinstance(data, dict):
            return data
        novo = data
        if _som_sem_volume(data.get("speaker")):
            novo = {k: v for k, v in data.items() if k != "speaker"}
            _contar_o_som_descartado(str(data.get("name", "")), ())
        controles = data.get("controllers")
        if isinstance(controles, dict) and any(
            isinstance(c, dict) and _som_sem_volume(c.get("speaker")) for c in controles.values()
        ):
            novo = {**novo, "controllers": {
                uniq: ({k: v for k, v in c.items() if k != "speaker"}
                       if isinstance(c, dict) and _som_sem_volume(c.get("speaker")) else c)
                for uniq, c in controles.items()
            }}
            _contar_o_som_descartado(str(data.get("name", "")), tuple(sorted(
                str(u) for u, c in controles.items()
                if isinstance(c, dict) and _som_sem_volume(c.get("speaker")))))
        return novo

    @model_validator(mode="before")
    @classmethod
    def _a_mascara_de_cada_controle_vira_o_modo(cls, data: Any) -> Any:
        """A máscara que cada controle tinha vira o modo único do perfil (``mode``).

        D-2710-O-MODO-E-UM-SO-PARA-TODOS-OS-CONTROLES: vale o que o jogo via
        (:func:`~hefesto_dualsense4unix.integrations.virtual_pad.modo_do_par`). Todas iguais,
        essa; misturadas, a que casa com o caminho escrito, senão a mais frequente, e no
        empate a do primeiro controle. No ``gamepad`` o caminho se alinha ao modo
        (:func:`~hefesto_dualsense4unix.integrations.virtual_pad.par_do_modo`); sem ``mode``,
        ganha o ``gamepad``. A chave sai na próxima gravação; perfil sem a chave não muda. O diário
        conta a migração uma vez por processo, e de novo só se o resultado mudar.
        """
        if not isinstance(data, dict):
            return data
        controles = data.get("controllers")
        if not isinstance(controles, dict):
            return data
        if not any(isinstance(c, dict) and "mascara" in c for c in controles.values()):
            return data
        sem_chave = {
            uniq: ({k: v for k, v in c.items() if k != "mascara"} if isinstance(c, dict) else c)
            for uniq, c in controles.items()
        }
        novo = {**data, "controllers": sem_chave}
        modo_bruto = data.get("mode")
        secao = dict(modo_bruto) if isinstance(modo_bruto, dict) else {"kind": "gamepad"}
        caminho_escrito = secao.get("caminho")
        mascaras = _as_mascaras_dos_controles(controles, caminho_escrito)
        if not mascaras:
            return novo
        from hefesto_dualsense4unix.integrations.virtual_pad import par_do_modo

        caminho, mascara = par_do_modo(_a_mascara_que_fica(mascaras, caminho_escrito))
        secao["gamepad_flavor"] = mascara
        if secao.get("kind") == "gamepad":
            secao["caminho"] = caminho
        novo["mode"] = secao
        perfil = str(data.get("name", ""))
        if _MIGRACOES_JA_CONTADAS.get(perfil) != (mascara, tuple(mascaras)):
            _MIGRACOES_JA_CONTADAS[perfil] = (mascara, tuple(mascaras))
            get_logger(__name__).info(
                "mascara_por_controle_virou_o_modo", perfil=perfil, modo=mascara, de=mascaras,
            )
        return novo

    @model_validator(mode="before")
    @classmethod
    def _a_marca_de_antes_vira_o_estilo(cls, data: Any) -> Any:
        """O perfil de fora que ainda traz ``marcas`` carrega: a marca vira o estilo.

        «Visual novel» e «Reservado» eram marcas por cima do estilo; hoje são estilos da lista.
        Sem estilo escrito, a primeira marca conhecida passa a ser o estilo; com estilo, o
        estilo vence e a marca cai (uma linha de log). O campo não volta ao arquivo.
        """
        if not isinstance(data, dict) or "marcas" not in data:
            return data
        sem_marcas = {k: v for k, v in data.items() if k != "marcas"}
        marcas = data["marcas"] if isinstance(data["marcas"], (list, tuple)) else []
        do_estilo = next(
            (m for m in marcas if isinstance(m, str) and m in _MARCAS_QUE_VIRARAM_ESTILO), None
        )
        if do_estilo is None:
            return sem_marcas
        if sem_marcas.get("estilo"):
            get_logger(__name__).info(
                "marca_do_perfil_cai_o_estilo_vence",
                perfil=str(data.get("name", "")), marca=do_estilo, estilo=sem_marcas["estilo"],
            )
            return sem_marcas
        return {**sem_marcas, "estilo": do_estilo}

    @field_validator("name")
    @classmethod
    def _name_nonempty(cls, value: str) -> str:
        if (frase := recusa_do_nome_do_perfil(value)) is not None:
            raise ValueError(frase)
        return value

    def renomeado(self, nome: str, **campos: Any) -> Profile:
        """Este perfil com outro `name` (e `campos`), validado como na leitura.

        O `model_copy(update={"name": …})` não roda o validador do nome, e o arquivo gravado com
        nome que não serve some da lista na leitura seguinte.
        """
        return type(self).model_validate({**self.model_dump(), **campos, "name": nome})

    @field_validator("escolhas_de_fabrica", mode="before")
    @classmethod
    def _as_escolhas_de_fabrica_so_de_campo_que_existe(cls, value: object) -> object:
        """Só o campo que a seção densa conhece fica; o resto cai e o perfil carrega.

        ``escolhas_de_fabrica`` diz, por seção densa do arquivo (``leds``, ``rumble``,
        ``mouse``), os campos que o jogo escolheu IGUAIS ao valor de fábrica: sem a marca,
        o igual à fábrica é a cópia que o arquivo denso sempre carregou, e o computador vale.
        """
        if not isinstance(value, dict):
            return None
        campos_da_secao = {
            "leds": LedsConfig.model_fields, "rumble": RumbleConfig.model_fields,
            "mouse": ProfileMouseConfig.model_fields,
        }
        limpo: dict[str, list[str]] = {}
        for secao, campos in value.items():
            conhecidos = campos_da_secao.get(secao)
            if conhecidos is None or not isinstance(campos, (list, tuple)):
                continue
            ficam = sorted({c for c in campos if isinstance(c, str) and c in conhecidos})
            if ficam:
                limpo[secao] = ficam
        return limpo or None

    @field_validator("nome_do_jogo", mode="before")
    @classmethod
    def _nome_do_jogo_limpo(cls, value: object) -> str | None:
        """Texto aparado; vazio ou de outro tipo vira «sem nome», e o perfil carrega."""
        if not isinstance(value, str):
            return None
        return value.strip() or None

    @field_validator("criado_em", "modificado_em", mode="before")
    @classmethod
    def _data_legivel_ou_nenhuma(cls, value: object) -> str | None:
        """Data ilegível vira «sem data»: um carimbo estragado não derruba o perfil."""
        if not isinstance(value, str):
            return None
        try:
            datetime.fromisoformat(value)
        except ValueError:
            get_logger(__name__).warning("data_do_perfil_ilegivel", valor=value)
            return None
        return value

    @field_validator("button_actions")
    @classmethod
    def _validate_button_actions(
        cls, value: dict[str, str] | None
    ) -> dict[str, str] | None:
        """Recusa botão que a tela não mostra e ação que o vocabulário não tem.

        AS DUAS RECUSAS SÃO DERIVADAS, e é o que as impede de envelhecer: os
        nomes válidos saem de `core/acoes_de_botao.BOTOES` e `.ACOES`, que por
        sua vez saem dos mapas do produto. Uma lista escrita aqui seria a quarta
        cópia do mesmo fato — e a que ninguém lembraria de atualizar.

        O ERRO NOMEIA O QUE ACEITA. Um perfil que chega de outra máquina com um
        botão que esta versão não conhece precisa dizer QUAL, senão a mensagem
        vira "perfil inválido" e a pessoa perde a tarde.
        """
        if value is None:
            return value
        from hefesto_dualsense4unix.core.acoes_de_botao import ACOES, BOTOES

        for botao, acao in value.items():
            if botao not in BOTOES:
                raise ValueError(
                    f"button_actions: {botao!r} não é um dos botões da tela. "
                    f"Os que existem: {', '.join(BOTOES)}"
                )
            if not isinstance(acao, str) or not (
                acao in ACOES or _e_combinacao_de_teclas(acao)
            ):
                raise ValueError(
                    f"button_actions[{botao!r}]: {acao!r} não é uma ação "
                    f"conhecida. As que existem estão em "
                    f"`core/acoes_de_botao.ACOES`, fora as combinações "
                    f"de teclas `KEY_*` que o sistema conhece (a tecla que a "
                    f"tela «Mapa do controle» grava)."
                )
        return value

    @field_validator("remapeamento")
    @classmethod
    def _validate_remapeamento(
        cls, value: dict[str, str] | None
    ) -> dict[str, str] | None:
        """A troca que o produto sabe fazer, limpa — ou a recusa nomeando."""
        if value is None:
            return None
        from hefesto_dualsense4unix.core.remapeamento_de_botao import resolver

        return resolver(value) or None

    @field_validator("key_bindings")
    @classmethod
    def _validate_key_bindings(
        cls, value: dict[str, list[str]] | None
    ) -> dict[str, list[str]] | None:
        """Rejeita tokens fora do padrão ou KEY_* que o teclado virtual não emite."""
        if value is None:
            return value
        for button, tokens in value.items():
            if not isinstance(tokens, list):
                raise ValueError(
                    f"key_bindings[{button!r}] precisa ser lista, recebeu "
                    f"{type(tokens).__name__}"
                )
            for idx, tok in enumerate(tokens):
                if not isinstance(tok, str):
                    raise ValueError(
                        f"key_bindings[{button!r}][{idx}] precisa ser str, "
                        f"recebeu {type(tok).__name__}"
                    )
                if not _KEY_BINDING_TOKEN_RE.match(tok):
                    raise ValueError(
                        f"key_bindings[{button!r}][{idx}]={tok!r} não casa "
                        f"padrão 'KEY_*' ou '__TOKEN__'"
                    )
                if tok.startswith("KEY_") and not _tecla_que_o_no_emite(tok):
                    raise ValueError(
                        f"key_bindings[{button!r}][{idx}]={tok!r} não é uma tecla "
                        f"que o teclado virtual emite"
                    )
        return value

    @field_validator("controllers", mode="after")
    @classmethod
    def _validate_controllers_keys(
        cls, value: dict[str, ControllerOverrides] | None
    ) -> dict[str, ControllerOverrides] | None:
        """Chave do mapa = MAC normalizado (12 hex); rejeita degenerados."""
        if value is None:
            return value
        from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

        canonizado: dict[str, ControllerOverrides] = {}
        for key, overrides in value.items():
            mac = norm_mac(key)
            if mac is None or len(mac) != 12:
                raise ValueError(
                    f"controllers: chave {key!r} não é um MAC de 12 dígitos "
                    "hex (ex.: 'aabbcc000002')"
                )
            if mac.startswith("000000") or mac == "ffffffffffff":
                raise ValueError(
                    f"controllers: chave {key!r} é um uniq degenerado — não "
                    "identifica um controle único (visto em receivers 2.4G "
                    "e no Pro Controller)"
                )
            if mac in canonizado:
                raise ValueError(
                    "controllers: chaves duplicadas após normalização "
                    f"({mac!r}) — remova uma das grafias"
                )
            canonizado[mac] = overrides
        return canonizado

    def matches(self, window_info: dict[str, Any]) -> bool:
        return self.match.matches(window_info)

    @property
    def so_entra_por_evento(self) -> bool:
        """Perfil de «Aplicar em: Eventos» cujo momento não é a janela: a janela não o ativa."""
        return self.alvo == "eventos" and self.evento != "programa_aberto"

    @property
    def e_catch_all(self) -> bool:
        """True quando o perfil casa com QUALQUER janela."""
        if isinstance(self.match, MatchAny):
            return True
        if isinstance(self.match, MatchManual):
            return False
        criteria = self.match
        return not (
            criteria.window_class
            or criteria.window_title_regex
            or criteria.process_name
        )


_CLASSES_DE_JOGO_CONHECIDAS: frozenset[str] = frozenset()


def registrar_classes_de_jogo(classes: object) -> None:
    """Declara QUAIS `wm_class` de fora da Steam são de jogo. Um dono só."""
    global _CLASSES_DE_JOGO_CONHECIDAS
    if not isinstance(classes, (list, tuple, set, frozenset)):
        _CLASSES_DE_JOGO_CONHECIDAS = frozenset()
        return
    _CLASSES_DE_JOGO_CONHECIDAS = frozenset(
        c.strip().casefold() for c in classes if isinstance(c, str) and c.strip()
    )


def classes_de_jogo_conhecidas() -> frozenset[str]:
    """O cadastro de agora — o ÚNICO leitor do módulo, e o de fora também."""
    return _CLASSES_DE_JOGO_CONHECIDAS


def e_endereco_de_jogo(wm_class: object) -> bool:
    """Esta `wm_class` endereça um JOGO?"""
    if not isinstance(wm_class, str):
        return False
    if steam_appid_from_wm_class(wm_class) is not None:
        return True
    return wm_class.strip().casefold() in classes_de_jogo_conhecidas()


def perfil_e_regra_de_jogo(profile: Profile | None, window_info: dict[str, Any]) -> bool:
    """True quando o perfil é a regra PRÓPRIA do jogo em foco."""
    match = getattr(profile, "match", None)
    if not isinstance(match, MatchCriteria) or not match.window_class:
        return False
    wm_class = str(window_info.get("wm_class") or "")
    if not e_endereco_de_jogo(wm_class):
        return False
    return _casa_sem_caixa(wm_class, match.window_class)


def perfil_e_de_jogo(profile: Profile | None) -> bool:
    """True quando o perfil é de um JOGO, olhando só o arquivo dele (sem a janela em foco).

    É de jogo o perfil específico que diz servir para jogar (o modo, pelo
    :func:`perfil_declara_modo_de_jogo`) ou cuja regra endereça um jogo (o
    ``steam_app_N`` ou uma classe do cadastro). OS-QUATRO-EM-HARMONIA-01, item 4.
    """
    if profile is None or bool(getattr(profile, "e_catch_all", True)):
        return False
    if perfil_declara_modo_de_jogo(profile):
        return True
    match = getattr(profile, "match", None)
    if not isinstance(match, MatchCriteria):
        return False
    return any(e_endereco_de_jogo(classe) for classe in match.window_class)


def normalizar_gamepad_flavor(valor: object) -> MascaraDeGamepad | None:
    """Converte uma máscara CRUA na forma fechada que `ProfileModeConfig` aceita."""
    if valor == "dualsense":
        return "dualsense"
    if valor == "xbox":
        return "xbox"
    if valor == "nintendo":
        return "nintendo"
    return None


def perfil_declara_modo_de_jogo(profile: Profile | None) -> bool:
    """True quando o perfil DIZ, no próprio arquivo, que serve para jogar."""
    if profile is None:
        return False
    if bool(getattr(profile, "e_catch_all", True)):
        return False
    kind = getattr(getattr(profile, "mode", None), "kind", None)
    return kind in ("gamepad", "native")


def resolver_teclado_emulado(profile: Profile | None, flag_global: bool) -> bool:
    """A precedência da T14 (Z4, 24/08/2026), PURA: perfil com opinião VENCE."""
    if profile is None or profile.teclado_emulado is None:
        return flag_global
    return profile.teclado_emulado


BRILHO_DA_BARRA_NA_ECONOMIA = 0.3

BRILHO_DAS_LUZES_NA_ECONOMIA: Literal["fraco"] = "fraco"

POLITICA_DA_VIBRACAO_NA_ECONOMIA: Literal["economia"] = "economia"

FATOR_DO_GATILHO_NA_ECONOMIA = 0.5

FORCAS_DO_GATILHO: dict[str, tuple[int, ...]] = {
    "Rigid": (1,),
    "SimpleRigid": (0,),
    "PulseA": (2,),
    "PulseB": (2,),
    "Resistance": (1,),
    "Bow": (2, 3),
    "SemiAutoGun": (2,),
    "AutoGun": (1,),
    "Machine": (2, 3),
    "Feedback": (1,),
    "Weapon": (2,),
    "Vibration": (1,),
    "SlopeFeedback": (2, 3),
    "MultiPositionFeedback": tuple(range(10)),
    "MultiPositionVibration": tuple(range(1, 11)),
}

MODOS_DE_GATILHO_SEM_FORCA: frozenset[str] = frozenset(
    {"Off", "Pulse", "Galloping", "Custom"}
)


class PecaDaEconomia(NamedTuple):
    """Uma coisa que gasta bateria, e o que a economia faz com essa peça."""

    nome: str
    o_que_faz: str
    ponto_de_aplicacao: str | None


A_ECONOMIA_EM_CADA_PECA: tuple[PecaDaEconomia, ...] = (
    PecaDaEconomia(
        "Barra de luz",
        f"Brilho até {round(BRILHO_DA_BARRA_NA_ECONOMIA * 100)}%, na mesma cor.",
        "hefesto_dualsense4unix.profiles.schema:leds_na_economia",
    ),
    PecaDaEconomia(
        "Luzes de número",
        "Brilho Fraco, com o número do jogador aceso.",
        "hefesto_dualsense4unix.profiles.schema:leds_na_economia",
    ),
    PecaDaEconomia(
        "Vibração",
        "O teto da Economia, nos dois motores e na háptica.",
        "hefesto_dualsense4unix.profiles.schema:vibracao_na_economia",
    ),
    PecaDaEconomia(
        "Gatilhos",
        "O mesmo efeito, no mesmo ponto, com metade da força.",
        "hefesto_dualsense4unix.profiles.schema:gatilho_na_economia",
    ),
    PecaDaEconomia(
        "Microfone",
        "Fica como está: é escolha de privacidade, não de bateria "
        "(D-PERFIL-DE-DESEMPENHO, 24/08/2026).",
        None,
    ),
    PecaDaEconomia(
        "Alto-falante",
        "Fica como está: o volume é o que se ouve, e baixar seria perder o som.",
        None,
    ),
    PecaDaEconomia(
        "Giroscópio",
        "Fica como está: o DualSense não tem comando que desligue a IMU, e "
        "desligar seria perder a mira.",
        None,
    ),
)


def economia_vale(escolha_do_controle: bool | None, mesa_em_economia: bool) -> bool:
    """A economia vale nesta peça? A regra entre o global e o do controle."""
    return bool(mesa_em_economia) or escolha_do_controle is True


def mesa_em_economia(teto_da_mesa: str | None) -> bool:
    """A chave do Perfil Global de Bateria liga a economia na mesa inteira?"""
    from hefesto_dualsense4unix.core.rumble import teto_do_orcamento

    return teto_do_orcamento(teto_da_mesa) is not None


_FONTE_DA_DECLARACAO: Any = None


def registrar_declaracao_da_mesa(fonte: Any) -> None:
    """O daemon diz de onde ler a declaração da mesa (o ``maquina.json`` vivo)."""
    global _FONTE_DA_DECLARACAO
    _FONTE_DA_DECLARACAO = fonte if callable(fonte) else None


def _declaracao_viva() -> Any:
    """A declaração de agora, ou ``None``. Fonte que levanta é ``None``."""
    fonte = _FONTE_DA_DECLARACAO
    if fonte is None:
        return None
    try:
        return fonte()
    except Exception:
        return None


def economia_da_declaracao(declaracao: Any) -> tuple[bool, frozenset[str]]:
    """``(a mesa em «Bateria longa», os uniq que ligaram a sua)`` de UMA declaração."""
    orcamento = getattr(declaracao, "orcamento", None)
    teto = getattr(orcamento, "teto", None)
    mesa = mesa_em_economia(teto if isinstance(teto, str) else None)
    controles = getattr(declaracao, "controles", None)
    if not isinstance(controles, dict):
        return mesa, frozenset()
    ligados = frozenset(
        uniq
        for uniq, declarado in controles.items()
        if isinstance(uniq, str) and getattr(declarado, "economia", None) is True
    )
    return mesa, ligados


def economia_da_mesa() -> bool:
    """A mesa está em «Bateria longa» AGORA?"""
    return economia_da_declaracao(_declaracao_viva())[0]


def controles_em_economia() -> frozenset[str]:
    """Os ``uniq`` (doze hexa) cujo controle LIGOU a sua economia, AGORA."""
    return economia_da_declaracao(_declaracao_viva())[1]


def _escritos(modelo: BaseModel) -> dict[str, Any]:
    """Só os campos que o modelo ESCREVEU — o vocabulário parcial do override."""
    return modelo.model_dump(exclude_unset=True)


def _forca_na_economia(valor: int) -> int:
    """Metade da força, com piso 1. Zero continua zero: é zona inativa."""
    import math

    if valor <= 0:
        return valor
    return max(1, math.ceil(valor * FATOR_DO_GATILHO_NA_ECONOMIA))


def gatilho_na_economia(gatilho: TriggerConfig) -> TriggerConfig:
    """O mesmo gatilho, no mesmo modo e no mesmo ponto, com a força no teto."""
    indices = FORCAS_DO_GATILHO.get(gatilho.mode)
    if not indices or not gatilho.params:
        return gatilho.model_copy()
    params: list[int] | list[list[int]]
    if gatilho.is_nested:
        aninhado: list[list[int]] = gatilho.params  # type: ignore[assignment]
        params = [[_forca_na_economia(int(v)) for v in sub] for sub in aninhado]
    else:
        plano: list[int] = list(gatilho.params)  # type: ignore[arg-type]
        for i in indices:
            if i < len(plano):
                plano[i] = _forca_na_economia(int(plano[i]))
        params = plano
    return TriggerConfig(mode=gatilho.mode, params=params)


def gatilhos_na_economia(
    dele: TriggersConfig | None, do_perfil: TriggersConfig | None
) -> TriggersConfig | None:
    """Os gatilhos de UMA peça na economia, lado a lado."""
    lados: dict[str, Any] = {}
    for lado in ("left", "right"):
        escrito = dele is not None and lado in dele.model_fields_set
        if escrito:
            fonte = getattr(dele, lado)
        elif do_perfil is not None:
            fonte = getattr(do_perfil, lado)
        else:
            continue
        lados[lado] = gatilho_na_economia(fonte)
    if not lados:
        return dele
    if dele is not None and dele.intensidade is not None:
        lados["intensidade"] = dele.intensidade
    return TriggersConfig(**lados)


def leds_na_economia(
    dele: LedsConfig | None, do_perfil: LedsConfig | None
) -> LedsConfig | None:
    """A luz de UMA peça na economia — o brilho no teto, a cor de sempre."""
    campos = _escritos(dele) if dele is not None else {}
    if "lightbar_brightness" in campos:
        brilho: float | None = float(campos["lightbar_brightness"])
    elif do_perfil is not None:
        brilho = float(do_perfil.lightbar_brightness)
    else:
        brilho = None
    if brilho is not None:
        campos["lightbar_brightness"] = min(brilho, BRILHO_DA_BARRA_NA_ECONOMIA)
    if do_perfil is not None or "player_led_brightness" in campos:
        campos["player_led_brightness"] = BRILHO_DAS_LUZES_NA_ECONOMIA
    if not campos:
        return dele
    return LedsConfig.model_validate(campos)


def leds_do_perfil_na_economia(leds: LedsConfig) -> LedsConfig:
    """A seção GLOBAL da luz com a economia — a da mesa em «Bateria longa»."""
    return leds.model_copy(
        update={
            "lightbar_brightness": min(
                float(leds.lightbar_brightness), BRILHO_DA_BARRA_NA_ECONOMIA
            ),
            "player_led_brightness": BRILHO_DAS_LUZES_NA_ECONOMIA,
        }
    )


def gatilhos_do_perfil_na_economia(triggers: TriggersConfig) -> TriggersConfig:
    """A seção GLOBAL dos gatilhos com a economia — os dois lados."""
    return TriggersConfig(
        left=gatilho_na_economia(triggers.left),
        right=gatilho_na_economia(triggers.right),
    )


MODO_SEM_EFEITO_DO_GATILHO = "Off"


def _sem_efeito() -> TriggerConfig:
    return TriggerConfig(mode=MODO_SEM_EFEITO_DO_GATILHO, params=[])


def decidir_o_modo_dos_gatilhos(escrito: str | None, todos_sem_efeito: bool) -> str:
    """A REGRA do modo dos gatilhos, para quem lê o perfil como modelo ou como JSON.

    O que está escrito (``triggers.modo``) manda. Sem nada escrito vale o que o
    perfil já diz, e nada se reescreve: Automático só quando os dois gatilhos
    globais e todo lado escrito de cada controle são «—» (``Off``);
    qualquer outra coisa é Personalizado.
    """
    if escrito in (MODO_AUTOMATICO, MODO_PERSONALIZADO) or extensao_do_modo(escrito):
        return str(escrito)
    return MODO_AUTOMATICO if todos_sem_efeito else MODO_PERSONALIZADO


def decidir_o_modo_da_luz(
    escrito: str | None, cores_automaticas: bool, tem_cor_propria: bool
) -> str:
    """A REGRA do modo da iluminação, para quem lê o perfil como modelo ou como JSON.

    O que está escrito (``leds.modo``) manda. Sem nada escrito vale o que o
    perfil já diz: Automático quando as cores automáticas estão ligadas e
    nenhuma cor própria foi guardada; qualquer outra coisa é Personalizado.
    """
    if escrito in (MODO_AUTOMATICO, MODO_PERSONALIZADO) or extensao_do_modo(escrito):
        return str(escrito)
    return MODO_AUTOMATICO if cores_automaticas and not tem_cor_propria else MODO_PERSONALIZADO


def _leds_sem_a_cor(leds: LedsConfig | None) -> LedsConfig | None:
    """A luz de um controle sem a cor escolhida; o resto (brilho, números) fica."""
    if leds is None:
        return None
    resto = {
        campo: valor for campo, valor in _escritos(leds).items()
        if campo not in ("lightbar", "lightbar_para_o_numero")
    }
    return LedsConfig.model_validate(resto) if resto else None


def perfil_no_modo(profile: Profile, vivas: frozenset[str] = frozenset()) -> Profile:
    """A VISTA do perfil que vai ao aparelho, com os modos postos.

    Só o que foi ESCRITO como Automático age: o perfil de antes, sem ``modo``,
    segue como está. No Automático dos gatilhos os dois lados de todo controle
    saem em «—» e no da luz nenhuma cor escolhida vale — a cor é a do
    plástico. As escolhas continuam no disco, e voltam ao Personalizado.
    """
    update: dict[str, Any] = {}
    if secao_calada(profile.triggers.modo, vivas):
        update["triggers"] = TriggersConfig(
            left=_sem_efeito(), right=_sem_efeito(), modo=profile.triggers.modo)
    controles = dict(profile.controllers or {})
    mexeu = False
    if secao_calada(profile.triggers.modo, vivas):
        for chave, dele in controles.items():
            if dele.triggers is None:
                continue
            lados: dict[str, Any] = {lado: _sem_efeito() for lado in ("left", "right")
                                     if lado in dele.triggers.model_fields_set}
            if dele.triggers.intensidade is not None:
                lados["intensidade"] = dele.triggers.intensidade
            controles[chave] = dele.model_copy(
                update={"triggers": TriggersConfig.model_validate(lados) if lados else None})
            mexeu = True
    if secao_calada(profile.leds.modo, vivas):
        update["leds"] = profile.leds.model_copy(
            update={"lightbar": (0, 0, 0), "auto_player_colors": True})
        for chave, dele in controles.items():
            if dele.leds is not None:
                controles[chave] = dele.model_copy(
                    update={"leds": _leds_sem_a_cor(dele.leds)})
                mexeu = True
    if mexeu:
        update["controllers"] = controles
    return _controles_no_modo(profile.model_copy(update=update) if update else profile, vivas)


def _mult_da_vibracao(policy: str | None, custom_mult: float | None) -> float | None:
    """Multiplicador de uma política FIXA de rumble, ou None se não há.

    Fonte única: a MESMA tabela `RUMBLE_POLICY_MULT` que o daemon usa
    (`daemon.subsystems.rumble`), com import lazy — `profiles/` não importa
    `daemon/` no topo. `auto` devolve None de propósito: ele não é um número,
    é uma função da bateria (ver `ControllerRumbleOverride`).
    """
    if policy is None:
        return None
    if policy == "custom":
        return None if custom_mult is None else float(custom_mult)
    from hefesto_dualsense4unix.daemon.subsystems.rumble import RUMBLE_POLICY_MULT

    return RUMBLE_POLICY_MULT.get(policy)


def vibracao_na_economia(
    do_usuario: ControllerRumbleOverride | None,
    politica_do_perfil: str | None,
    custom_do_perfil: float | None = None,
    *,
    mesa: bool = False,
) -> ControllerRumbleOverride | None:
    """A vibração de UMA peça sob o teto da economia."""
    base = _mult_da_vibracao(politica_do_perfil or "balanceado", custom_do_perfil)
    if base is None or base <= 0.0:
        return do_usuario
    escrito = do_usuario is not None and "policy" in do_usuario.model_fields_set
    da_peca = (
        _mult_da_vibracao(do_usuario.policy, do_usuario.custom_mult)
        if escrito and do_usuario is not None
        else base
    )
    if da_peca is None:
        return do_usuario
    teto = base if mesa else _mult_da_vibracao(POLITICA_DA_VIBRACAO_NA_ECONOMIA, None)
    if teto is None or da_peca <= teto:
        return do_usuario
    campos = _escritos(do_usuario) if do_usuario is not None else {}
    campos.pop("policy", None)
    campos.pop("custom_mult", None)
    if not mesa:
        campos["policy"] = POLITICA_DA_VIBRACAO_NA_ECONOMIA
    if not campos:
        return None
    return ControllerRumbleOverride.model_validate(campos)


E_CONTRATO = "contrato"

E_OBRIGATORIO = "obrigatório"

E_SECAO = "seção"

NASCE_NO_ESQUEMA = "no-esquema"

NASCE_NO_LEITOR = "no-leitor"

NASCE_NA_ADOCAO = "na-adoção"

AGUARDA_A_PALAVRA_DO_USUARIO = "aguarda-a-palavra-do-usuario"

PILHA_DAS_FEATURES = frozenset(
    {NASCE_NO_ESQUEMA, NASCE_NO_LEITOR, NASCE_NA_ADOCAO, AGUARDA_A_PALAVRA_DO_USUARIO}
)


class Nascimento(NamedTuple):
    """De onde vem o valor de um campo quando ninguém opinou."""

    onde: str
    razao: str
    dono: str = ""
    falta: str = ""


NASCIMENTO_DOS_CAMPOS: dict[str, Nascimento] = {
    "MatchAny.type": Nascimento(
        E_CONTRATO, "Discriminador da união; é o NOME do sentinel, não um valor."
    ),
    "MatchManual.type": Nascimento(
        E_CONTRATO, "Discriminador da união; ver `MatchAny.type`."
    ),
    "MatchCriteria.type": Nascimento(
        E_CONTRATO, "Discriminador da união; ver `MatchAny.type`."
    ),
    "MatchCriteria.window_class": Nascimento(
        E_CONTRATO,
        "Lista vazia é critério IGNORADO em `matches`. Semear uma classe de "
        "fábrica faria todo perfil casar com a janela errada.",
    ),
    "MatchCriteria.window_title_regex": Nascimento(
        E_CONTRATO,
        "`None` é critério ignorado. Um regex de fábrica casaria com título "
        "nenhum ou com todos, e as duas coisas são piores que não perguntar.",
    ),
    "MatchCriteria.process_name": Nascimento(
        E_CONTRATO, "Mesma regra do `window_class`: lista vazia não é condição."
    ),
    "TriggerConfig.mode": Nascimento(
        E_OBRIGATORIO,
        "Quem constrói um gatilho diz qual é o modo. O nascimento é decidido "
        "no pai, `TriggersConfig.left`/`right`.",
    ),
    "TriggerConfig.params": Nascimento(
        E_CONTRATO,
        "Vazio não é 'desligado': é 'este modo não pede parâmetro' (`Off`, "
        "`Pulse`). Modo que pede e não recebe estoura em `build_from_name`, "
        "que é a borda certa.",
    ),
    "TriggersConfig.left": Nascimento(
        E_CONTRATO,
        "Nasce no «—» (`Off`) desde 03/11/2026: o gatilho de perfil novo não resiste até alguém "
        "escolher. De 20/09 a 03/11 nascia Rígido `[5, 200]`; o perfil gravado nesse tempo "
        "guarda o gatilho escrito e não muda.",
    ),
    "TriggersConfig.right": Nascimento(
        E_CONTRATO, "Ver `TriggersConfig.left`; os dois lados, sempre juntos."
    ),
    "LedsConfig.lightbar": Nascimento(
        NASCE_NO_LEITOR,
        "`(0, 0, 0)` é a cor do BROADCAST, e só vale com "
        "`auto_player_colors=False`. De fábrica a cor de cada peça sai da "
        "paleta por slot, então a barra nasce ACESA.",
        dono="hefesto_dualsense4unix.core.led_control:cores_sem_colisao",
    ),
    "LedsConfig.player_leds": Nascimento(
        NASCE_NO_LEITOR,
        "Cinco `False` é a lista do broadcast. Com as cores automáticas "
        "ligadas quem acende o LED do número é a COR-03 (D7), por slot.",
        dono="hefesto_dualsense4unix.core.led_control:cores_sem_colisao",
    ),
    "LedsConfig.lightbar_brightness": Nascimento(
        NASCE_NO_ESQUEMA, "1.0 é o topo da escala: a barra nasce no brilho máximo."
    ),
    "LedsConfig.player_led_brightness": Nascimento(
        NASCE_NO_ESQUEMA,
        "`\"fraco\"` é a decisão de 24/09 "
        "(`D-2409-AS-LUZES-DE-NUMERO-TEM-TRES-BRILHOS`): as luzes de número "
        "nascem no Fraco, e o produto MANDA esse degrau. O silêncio seria não "
        "mandar — o firmware no último degrau que alguém autorizou.",
    ),
    "LedsConfig.auto_player_colors": Nascimento(
        NASCE_NO_ESQUEMA,
        "`True` desde a COR-03. É ele que faz a barra e o LED do número "
        "nascerem acesos — os dois campos acima dependem deste.",
    ),
    "LedsConfig.modo": Nascimento(
        E_CONTRATO,
        "É a escolha do modo da aba Iluminação, não uma feature que nasce "
        "ligada. `None` = ninguém escolheu, e `decidir_o_modo_da_luz` lê o que o perfil "
        "já diz (cores automáticas ligadas e nenhuma cor própria = Automático). "
        "Semear um modo de fábrica reescreveria o perfil de quem já escolheu.",
    ),
    "TriggersConfig.modo": Nascimento(
        E_CONTRATO,
        "É a escolha do modo da aba Gatilhos. `None` = ninguém escolheu, e "
        "`decidir_o_modo_dos_gatilhos` lê o perfil: todo gatilho em «—» (`Off`) é "
        "Automático, o resto é Personalizado. Nada se reescreve.",
    ),
    "RumbleConfig.modo": Nascimento(
        E_CONTRATO,
        "É a escolha do modo da aba Vibração, não uma feature que nasce ligada. "
        "`None` = ninguém escolheu, e a aba segue o que o perfil já diz. "
        "Semear um modo de fábrica reescreveria o perfil de quem já escolheu.",
    ),
    "Profile.controles_modo": Nascimento(
        E_CONTRATO,
        "É a escolha do modo da aba Controles, não uma feature que nasce ligada. "
        "`None` = ninguém escolheu, e a aba segue o que o perfil já diz. "
        "Semear um modo de fábrica reescreveria o perfil de quem já escolheu.",
    ),
    "LedsConfig.lightbar_para_o_numero": Nascimento(
        E_CONTRATO,
        "É a PROCEDÊNCIA de uma cor gravada (para qual número a cor foi "
        "escolhida), não uma feature. `None` = sem procedência, tratado como "
        "LEGADO pelo resolvedor.",
    ),
    "LedsConfig.efeito": Nascimento(
        E_CONTRATO,
        "É a escolha do efeito da aba Iluminação, não uma feature que nasce muda. "
        "`None` = luz fixa: a barra continua acesa na cor de sempre, e nenhum efeito "
        "nasce ligado sozinho.",
    ),
    "RumbleConfig.passthrough": Nascimento(
        NASCE_NO_ESQUEMA, "`True`: a vibração que o jogo manda passa para o motor."
    ),
    "RumbleConfig.policy": Nascimento(
        NASCE_NO_LEITOR,
        "A VIBRAÇÃO JÁ NASCE BALANCEADA, e não é aqui. Medido em 20/09/2026: "
        "`DaemonConfig.rumble_policy` nasce `\"balanceado\"`, e `policy=None` "
        "é o perfil dizendo 'não mexo' — a política global segue valendo. "
        "ENCHER este default teria PREÇO medido: `apply_profile_rumble_policy` "
        "passaria a IMPOR balanceado em toda ativação, e a escolha manual do usuário "
        "(`rumble.policy_set`) seria desfeita na primeira troca de janela "
        "depois dos 30 s da trava. O que falta é a TELA mostrar o herdado, e "
        "isso é a VIBRA-ACESA-01.",
        dono="hefesto_dualsense4unix.daemon.lifecycle:DaemonConfig",
    ),
    "RumbleConfig.custom_mult": Nascimento(
        E_CONTRATO,
        "Só vale com `policy='custom'`; o validador do modelo recusa fora "
        "disso. Não é feature, é coerência de um par.",
    ),
    "ProfileMouseConfig.enabled": Nascimento(
        E_OBRIGATORIO, "Não existe seção de mouse sem opinião: quem a escreve diz."
    ),
    "ProfileMouseConfig.speed": Nascimento(
        E_CONTRATO,
        "Parâmetro da seção, não a feature — quem liga é o `enabled`. O "
        "`ge=1` do campo garante que nenhum nascimento seja mudo: a faixa "
        "1-12 do daemon não tem 'desligado'.",
    ),
    "ProfileMouseConfig.scroll_speed": Nascimento(
        E_CONTRATO, "Ver `ProfileMouseConfig.speed`; faixa 1-5, mesmo piso."
    ),
    "ProfileMouseConfig.point_and_click": Nascimento(
        E_CONTRATO,
        "Escolha do usuário na Navegação, e nada nasce ali: `None` é o molde Point and click. "
        "Não liga nem desliga nada, só nomeia o perfil.",
    ),
    "ProfileMicConfig.button_toggles_system": Nascimento(
        E_OBRIGATORIO, "Quem escreve a seção diz. O global nasce `True` no daemon."
    ),
    "ProfileMicConfig.volume": Nascimento(
        AGUARDA_A_PALAVRA_DO_USUARIO,
        "O ganho de captura não tem degrau de nascimento: a SOM-SEMPRE-01 pôs "
        "o ALTO-FALANTE em 100% na adoção e deixou o microfone de fora, "
        "escrito com todas as letras (*'o microfone continua SEM DONO'*).",
        falta="qual é o ganho de captura de fábrica, e se ele se escreve na adoção",
    ),
    "ProfileMicConfig.gain": Nascimento(
        NASCE_NO_LEITOR,
        "O ganho de ENTRADA é da PLACA DE SOM do controle, não do firmware — "
        "`None` quer dizer *não opino*, e quem responde é o elemento `cvolume` "
        "da placa, que já tem um valor. Escrever um default aqui poria o "
        "perfil mandando na amplificação de um aparelho que ele não conhece: "
        "a mesma placa responde 0-101 no DualSense e outra coisa em qualquer "
        "outro microfone. Só o número que o USUÁRIO arrastou vai ao disco.",
        dono="hefesto_dualsense4unix.integrations.ganho_do_microfone:definir",
    ),
    "ProfileMicConfig.muted": Nascimento(
        NASCE_NO_LEITOR,
        "O microfone NASCE NO AR desde 17/09/2026, e `None` herda isso — só "
        "`true` gravado no disco cala. A inversão é decisão de 18/09: todo "
        "controle nasce com tudo, e o silêncio do usuário vence porque é explícito.",
        dono="hefesto_dualsense4unix.integrations.plano_de_radio:microfone_nasce_ligado",
    ),
    "ProfileSpeakerConfig.volume": Nascimento(
        E_OBRIGATORIO,
        "Obrigatório por medição (SOM-02, armadilhas 1 e 2): seção sem volume "
        "tranca o alto-falante em zero, e nem o próprio mudo o solta.",
    ),
    "ProfileSpeakerConfig.muted": Nascimento(
        NASCE_NO_ESQUEMA, "`False`: o alto-falante nasce com voz. Não se mexe."
    ),
    "ProfileSpeakerConfig.rota": Nascimento(
        NASCE_NA_ADOCAO,
        "SOM-ROTA-02 (16/09): não escrever a rota NÃO é o lado neutro — o "
        "firmware cai no fone vazio. O controle passou a nascer em "
        "`ROTA_PADRAO_DO_SOM` na adoção, e o perfil calado herda isso.",
        dono="hefesto_dualsense4unix.core.backend_pydualsense:ROTA_PADRAO_DO_SOM",
    ),
    "ProfileSpeakerConfig.volume_padrao": Nascimento(
        NASCE_NA_ADOCAO,
        "O botão «Padrão» do volume (04/10/2026): ausente, vale o volume que o perfil escolheu, "
        "como antes; o perfil sem a seção também é Padrão, e o controle nasce nos 100% de "
        "sempre na adoção. Ligado, o perfil aplica esses 100% e guarda o `volume` do usuário.",
        dono="hefesto_dualsense4unix.core.backend_pydualsense:VOLUME_PADRAO_DO_SOM",
    ),
    "ProfileSpeakerConfig.fonte": Nascimento(
        NASCE_NO_LEITOR,
        "O MODELO DESTA TABELA: `None` cai no padrão da casa, `sfx`, por "
        "decisão de 08/09 (D-0809-NO-CABO-O-PADRAO-DO-SOM-E-SFX). Com "
        "`mix` de fábrica o controle viraria a saída de todo o som do PC "
        "sozinho — a justificativa está escrita ao lado do campo.",
        dono="hefesto_dualsense4unix.integrations.alto_falante_bt:FONTE_SFX",
    ),
    "ProfileModeConfig.kind": Nascimento(
        E_OBRIGATORIO, "Não existe seção de modo sem dizer qual modo."
    ),
    "ProfileModeConfig.gamepad_flavor": Nascimento(
        NASCE_NO_LEITOR,
        "`None` = o modo único que o computador escolheu: a máscara cai "
        "no `DaemonConfig.gamepad_flavor`, que nasce `dualsense`. O controle "
        "nunca fica SEM máscara.",
        dono="hefesto_dualsense4unix.daemon.subsystems.external_mask:mascara_efetiva",
    ),
    "ProfileModeConfig.caminho": Nascimento(
        NASCE_NO_LEITOR,
        "`None` = ninguém escolheu, e o caminho sai da máscara. A ordem de "
        "HERANÇA entre perfis tem defeito medido (perfil sem `caminho` herda "
        "o do jogo anterior) e o dono é o resolvedor, não este campo.",
        dono="hefesto_dualsense4unix.integrations.virtual_pad:caminho_resolvido",
    ),
    "ProfileModeConfig.arranjo": Nascimento(
        NASCE_NO_LEITOR,
        "`None` = o estilo de jogo não escolheu, e vale o arranjo do `desktop` guardado na "
        "sessão; sem ele, o Point and click.",
        dono="hefesto_dualsense4unix.utils.session:load_arranjo_do_desktop",
    ),
    "PonteConfirmada.kind": Nascimento(
        E_OBRIGATORIO, "Registro de uma confirmação; sem o modo não há o que registrar."
    ),
    "PonteConfirmada.gamepad_flavor": Nascimento(
        E_CONTRATO, "O que foi confirmado, não o que se pede. `None` = não se aplica."
    ),
    "PonteConfirmada.steam_input": Nascimento(
        E_CONTRATO, "`False` = não havia Steam Input quando confirmei. É fato, não pedido."
    ),
    "PonteConfirmada.confirmada_em": Nascimento(
        E_CONTRATO, "Carimbo de tempo da confirmação."
    ),
    "PonteConfirmada.confirmada_por": Nascimento(
        E_CONTRATO, "Procedência da confirmação (gesto, silêncio, escolha do usuário)."
    ),
    "ControllerRumbleOverride.policy": Nascimento(
        E_CONTRATO, "Override por peça: `None` = esta peça usa a seção global do perfil."
    ),
    "ControllerRumbleOverride.custom_mult": Nascimento(
        E_CONTRATO, "Ver `ControllerRumbleOverride.policy`."
    ),
    "ControllerRumbleOverride.motor_forte_pct": Nascimento(
        E_CONTRATO, "Ver `ControllerRumbleOverride.policy`."
    ),
    "ControllerRumbleOverride.motor_fraco_pct": Nascimento(
        E_CONTRATO, "Ver `ControllerRumbleOverride.policy`."
    ),
    "ControllerRumbleOverride.haptica": Nascimento(
        NASCE_NO_LEITOR,
        "`None` vale `HAPTICA_PCT_PADRAO` (75, o fator 1,5): a háptica por áudio nasce "
        "ligada, pela decisão de 17/09.",
        dono="hefesto_dualsense4unix.profiles.schema:pct_da_haptica",
    ),
    "ControllerRumbleOverride.efeito_haptico": Nascimento(
        NASCE_NO_LEITOR,
        "`None` vale «Do estilo» num perfil com estilo e «—» num perfil sem "
        "(`escolha_que_vale`). «—» e «Do estilo» guardados valem como escolhas.",
        dono="hefesto_dualsense4unix.profiles.formas_de_haptica:forma_que_vale",
    ),
    "ControllerRumbleOverride.efeito_imersao": Nascimento(
        NASCE_NO_LEITOR,
        "`None` vale «Do estilo» num perfil com estilo e «—» num perfil sem "
        "(`formas_de_haptica.escolha_que_vale`). «—» e «Do estilo» guardados valem como escolhas.",
        dono="hefesto_dualsense4unix.daemon.subsystems.padroes_de_vibracao:padrao_que_vale",
    ),
    "ControllerRumbleOverride.meus_toques": Nascimento(
        NASCE_NO_LEITOR,
        "`None` = este controle segue os meus toques do perfil (`Profile.meus_toques`), e o do "
        "perfil sem seção vibra só pelo que o jogo pede. A seção da peça vale inteira para a peça.",
        dono="hefesto_dualsense4unix.daemon.subsystems.meus_toques:ajustes_por_controle",
    ),
    "ControllerMicOverride.muted": Nascimento(
        E_CONTRATO,
        "Override por peça. O nascimento do microfone é global e já é NO AR — "
        "ver `ProfileMicConfig.muted`.",
    ),
    "ControllerMicOverride.volume": Nascimento(
        E_CONTRATO, "Override por peça; ver `ControllerMicOverride.muted`."
    ),
    "ControllerMicOverride.gain": Nascimento(
        E_CONTRATO, "Override por peça; ver `ProfileMicConfig.gain`."
    ),
    "ControllerSensoresOverride.giroscopio": Nascimento(
        NASCE_NO_LEITOR,
        "Aqui `None` NÃO é 'usa o global': é LIGADO, por "
        "D-AUDIO-E-GIRO-NASCEM-LIGADOS (25/08). Ausência de registro devolve "
        "os dois sensores de pé, e é o registro que o caminho quente consulta.",
        dono="hefesto_dualsense4unix.core.virtual_motion:EstadoDosSensores",
    ),
    "ControllerSensoresOverride.acelerometro": Nascimento(
        NASCE_NO_LEITOR,
        "Ver `ControllerSensoresOverride.giroscopio` — os dois sensores, cada "
        "um por si.",
        dono="hefesto_dualsense4unix.core.virtual_motion:EstadoDosSensores",
    ),
    "ControllerSensoresOverride.touchpad": Nascimento(
        NASCE_NO_ESQUEMA,
        "Ligado de padrão, por cabo ou Bluetooth e em todo estilo: nenhum estilo do "
        "perfil escreve o toque. Perfil velho sem o campo carrega Ligado.",
    ),
    "ControllerOverrides.leds": Nascimento(
        E_CONTRATO, "Seção ausente = esta peça herda a global do perfil (PERFIL-01)."
    ),
    "ControllerOverrides.triggers": Nascimento(
        E_CONTRATO, "Ver `ControllerOverrides.leds`."
    ),
    "ControllerOverrides.rumble": Nascimento(
        E_CONTRATO, "Ver `ControllerOverrides.leds`."
    ),
    "ControllerOverrides.speaker": Nascimento(
        E_CONTRATO, "Ver `ControllerOverrides.leds`."
    ),
    "ControllerOverrides.mic": Nascimento(E_CONTRATO, "Ver `ControllerOverrides.leds`."),
    "ControllerOverrides.sensores": Nascimento(
        E_CONTRATO, "Ver `ControllerOverrides.leds`."
    ),
    "ControllerOverrides.movimento": Nascimento(
        E_CONTRATO,
        "Seção ausente = esta peça segue a mira do perfil, e a do perfil não "
        "existe por padrão. É ARRANJO, como o `Profile.movimento`: ligada sem o "
        "gesto do usuário no chip «Mira Virtual», a câmera andaria com o controle na "
        "mesa.",
    ),
    "Profile.name": Nascimento(E_OBRIGATORIO, "Não há perfil sem nome."),
    "Profile.version": Nascimento(
        E_CONTRATO, "`1` é o único valor que o `Literal` aceita."
    ),
    "Profile.match": Nascimento(E_OBRIGATORIO, "Não há perfil sem regra de casamento."),
    "Profile.priority": Nascimento(
        E_CONTRATO,
        "`0` é o piso da faixa e significa 'não disputa'. Um número de fábrica "
        "faria todo perfil novo ganhar de um do usuário sem ele ter pedido.",
    ),
    "Profile.triggers": Nascimento(
        E_SECAO, "A seção nasce inteira; quem decide os dois lados é `TriggersConfig`."
    ),
    "Profile.leds": Nascimento(
        E_SECAO, "A seção nasce inteira; quem decide é `LedsConfig`."
    ),
    "Profile.rumble": Nascimento(
        E_SECAO, "A seção nasce inteira; quem decide é `RumbleConfig`."
    ),
    "Profile.key_bindings": Nascimento(
        NASCE_NO_LEITOR,
        "`None` HERDA o mapa de fábrica inteiro — quem silencia o teclado é "
        "`{}`, que não é `None`. O contrato já distingue os dois.",
        dono="hefesto_dualsense4unix.core.keyboard_mappings:DEFAULT_BUTTON_BINDINGS",
    ),
    "Profile.button_actions": Nascimento(
        NASCE_NO_LEITOR,
        "`None` herda o de fábrica INTEIRO, derivado dos mapas do produto. "
        "Nenhum botão da tela nasce sem ação.",
        dono="hefesto_dualsense4unix.core.acoes_de_botao:padrao",  # (noqa-acento)
    ),
    "Profile.remapeamento": Nascimento(
        NASCE_NO_LEITOR,
        "`None` = todos os botões passam intactos, que é o estado ÍNTEGRO da "
        "feature. Trocar botão de fábrica seria o oposto do que o usuário pediu.",
        dono="hefesto_dualsense4unix.core.remapeamento_de_botao:resolver",
    ),
    "Profile.ativacao": Nascimento(
        NASCE_NO_LEITOR,
        "`None` = todo botão passa como o controle o aperta, que é o estado ÍNTEGRO. "
        "Alternar, repetir ou esperar o toque longo é necessidade de quem joga, não de fábrica: "
        "ligado sem pedido, o botão ficaria preso ou demoraria a responder.",
        dono="hefesto_dualsense4unix.core.ativacao_de_botao:montar",
    ),
    "ControllerOverrides.ativacao": Nascimento(
        NASCE_NO_LEITOR,
        "`None` = esta peça segue a ativação do perfil, e a do perfil não existe por padrão. "
        "Ver `Profile.ativacao`.",
        dono="hefesto_dualsense4unix.core.ativacao_de_botao:montar",
    ),
    "ControllerOverrides.remapeamento": Nascimento(
        NASCE_NO_LEITOR,
        "`None` = esta peça segue a troca do perfil, e a do perfil não existe por padrão. "
        "Ver `Profile.remapeamento`.",
        dono="hefesto_dualsense4unix.core.remapeamento_de_botao:juntar",
    ),
    "ProfileAtivacaoConfig.alternar": Nascimento(
        E_CONTRATO, "Lista vazia = nenhum botão alterna; só existe por gesto de quem joga."
    ),
    "ProfileAtivacaoConfig.repetir": Nascimento(
        E_CONTRATO, "Lista vazia = nenhum botão repete; ver `ProfileAtivacaoConfig.alternar`."
    ),
    "ProfileAtivacaoConfig.longo": Nascimento(
        E_CONTRATO, "Mapa vazio = nenhum toque longo dispara outro botão."
    ),
    "ProfileAtivacaoConfig.duplo": Nascimento(
        E_CONTRATO, "Mapa vazio = nenhum toque duplo dispara outro botão."
    ),
    "ProfileAtivacaoConfig.longo_ms": Nascimento(
        E_CONTRATO,
        "Quanto segurar para valer como longo. 500 ms é a proposta de fábrica; o `ge=150` "
        "impede um tempo que confunde com o toque curto.",
    ),
    "ProfileAtivacaoConfig.duplo_ms": Nascimento(
        E_CONTRATO,
        "A janela do segundo toque. 300 ms é a proposta de fábrica; o `ge=100` impede um "
        "tempo que ninguém alcança.",
    ),
    "ProfileAtivacaoConfig.repete_apos_ms": Nascimento(
        E_CONTRATO, "Quanto segurar antes de repetir. 500 ms é a proposta de fábrica."
    ),
    "ProfileAtivacaoConfig.repete_por_segundo": Nascimento(
        E_CONTRATO, "A cadência da repetição. 6 por segundo é a proposta de fábrica."
    ),
    "ProfileAtivacaoConfig.repique_ms": Nascimento(
        E_CONTRATO,
        "Zero = não ignora aperto nenhum, que é o estado ÍNTEGRO: o filtro de tremor atrasa ou "
        "come aperto de quem não tem tremor. 120 ms é a proposta de fábrica ao ligar.",
    ),
    "ProfileAtivacaoConfig.aperto_minimo_ms": Nascimento(
        E_CONTRATO,
        "Zero = todo aperto conta. 50 ms é a proposta de fábrica ao ligar; o filtro soma a "
        "espera a cada aperto, então só existe por gesto de quem joga.",
    ),
    "ProfileAtivacaoConfig.travar": Nascimento(
        E_CONTRATO, "Lista vazia = nenhum botão trava; ver `ProfileAtivacaoConfig.alternar`."
    ),
    "ProfileAtivacaoConfig.ps_travado_ms": Nascimento(
        E_CONTRATO,
        "Zero = o gesto do PS pede os dois botões juntos, como sempre. 600 ms é a proposta de "
        "fábrica ao ligar, e o PS sozinho passa a esperar esse tempo para abrir a Steam.",
    ),
    "ProfileAtivacaoConfig.sequencia": Nascimento(
        E_CONTRATO, "Mapa vazio = nenhum botão toca sequência; só existe por gesto de quem joga."
    ),
    "PassoDeSequencia.botao": Nascimento(E_OBRIGATORIO, "Qual botão o passo aperta."),
    "PassoDeSequencia.ms": Nascimento(
        E_CONTRATO, "Zero = o passo seguinte sai junto; o último passo ignora o tempo."
    ),
    "SequenciaDeBotao.passos": Nascimento(E_OBRIGATORIO, "Sequência sem passo não existe."),
    "SequenciaDeBotao.jeito": Nascimento(
        E_CONTRATO, "Toca uma vez por aperto: o jeito que não repete nem prende nada."
    ),
    "SequenciaDeBotao.ritmo": Nascimento(
        E_CONTRATO, "O gravado: os tempos de quem gravou, sem pressa nem demora."
    ),
    "Profile.analogicos": Nascimento(
        NASCE_NO_LEITOR,
        "`None` = os analógicos e os gatilhos chegam ao jogo como o controle os entrega, que é "
        "o estado ÍNTEGRO. Zona morta, curva e troca são necessidade de quem joga, não de "
        "fábrica: ligadas sem pedido, o jogo ficaria com o movimento mudado.",
        dono="hefesto_dualsense4unix.core.curva_do_analogico:montar",
    ),
    "ControllerOverrides.analogicos": Nascimento(
        NASCE_NO_LEITOR,
        "`None` = esta peça segue os analógicos do perfil, e os do perfil não existem por "
        "padrão. Ver `Profile.analogicos`.",
        dono="hefesto_dualsense4unix.core.curva_do_analogico:montar",
    ),
    "ProfileAnalogicosConfig.zona_morta": Nascimento(
        E_CONTRATO, "Zero = nenhum curso morto no centro; o `le=50` deixa metade do curso viva."
    ),
    "ProfileAnalogicosConfig.zona_externa": Nascimento(
        E_CONTRATO, "Zero = o fim do curso é o do controle; o `le=30` deixa o curso inteiro útil."
    ),
    "ProfileAnalogicosConfig.curva": Nascimento(
        E_CONTRATO, "`linear` = o curso chega ao jogo como é; as outras são escolha de quem joga."
    ),
    "ProfileAnalogicosConfig.sensibilidade": Nascimento(
        E_CONTRATO, "100 = o curso do controle; de 50 a 150 %, a faixa que a norma de "
        "acessibilidade pede (XAG 107)."
    ),
    "ProfileAnalogicosConfig.inverter": Nascimento(
        E_CONTRATO, "Lista vazia = nenhum eixo invertido; só existe por gesto de quem joga."
    ),
    "ProfileAnalogicosConfig.trocar": Nascimento(
        E_CONTRATO, "Falso = cada analógico vai ao lado dele; só existe por gesto de quem joga."
    ),
    "ProfileAnalogicosConfig.mao": Nascimento(
        E_CONTRATO, "Vazio = nenhuma predefinição de uma mão; a mão é escolha de quem joga."
    ),
    "ProfileAnalogicosConfig.gatilho_inicio": Nascimento(
        E_CONTRATO, "Zero = o gatilho responde desde o começo do curso, como o controle entrega."
    ),
    "ProfileAnalogicosConfig.gatilho_fim": Nascimento(
        E_CONTRATO, "Zero = o gatilho chega ao fim só no fim do curso, como o controle entrega."
    ),
    "Profile.cursor": Nascimento(
        NASCE_NO_LEITOR,
        "`None` = o cursor anda como sempre (zona morta 20, curva 1,6, sem precisão, sem clique "
        "por permanência, sem clique travado). Esses ajustes são necessidade de quem joga, não "
        "de fábrica: ligados sem pedido, o cursor ficaria diferente.",
        dono="hefesto_dualsense4unix.integrations.uinput_mouse:montar_o_ajuste",
    ),
    "ProfileCursorConfig.zona_morta": Nascimento(
        E_CONTRATO, "20 é a zona morta de sempre (de 128); zero tira o curso morto."
    ),
    "ProfileCursorConfig.curva": Nascimento(
        E_CONTRATO, "1,6 é a curva de sempre; 1 é linear e 3 é a mais fechada."
    ),
    "ProfileCursorConfig.precisao_botao": Nascimento(
        E_CONTRATO, "Vazio = nenhum botão de precisão; só existe por gesto de quem joga."
    ),
    "ProfileCursorConfig.precisao": Nascimento(
        E_CONTRATO, "30 % é a proposta de fábrica ao escolher o botão; 100 não reduz nada."
    ),
    "ProfileCursorConfig.permanencia_ms": Nascimento(
        E_CONTRATO, "Zero = nenhum clique por permanência; clicar sozinho só por gesto de "
        "quem joga."
    ),
    "ProfileCursorConfig.clique_travado": Nascimento(
        E_CONTRATO, "Vazio = nenhum botão prende o clique; só existe por gesto de quem joga."
    ),
    "Profile.mouse": Nascimento(
        AGUARDA_A_PALAVRA_DO_USUARIO,
        "A ÚNICA assimetria que sobra depois da triagem: o teclado emulado "
        "nasce LIGADO no daemon e o mouse nasce DESLIGADO "
        "(`mouse_emulation_enabled=False`), os dois interruptores vizinhos na "
        "mesma aba. Ligar o ponteiro por padrão muda o desktop do usuário.",
        falta="se a emulação de mouse entra no 'tudo ativado' ou fica no gesto do usuário",
    ),
    "Profile.teclado_emulado": Nascimento(
        NASCE_NO_LEITOR,
        "`None` = a flag global manda, e a flag nasce `True`. O teclado emulado "
        "já nasce ligado.",
        dono="hefesto_dualsense4unix.daemon.lifecycle:DaemonConfig",
    ),
    "Profile.teclado_so_no_jogo": Nascimento(
        NASCE_NO_LEITOR,
        "`None` = o teclado digita fora do jogo, como sempre. «Só dentro do jogo» "
        "é escolha do usuário na Função do teclado, e nada nasce nele.",
        dono="hefesto_dualsense4unix.daemon.subsystems.mouse:trocar_a_tabela_no_jogo",
    ),
    "Profile.teclado_sempre": Nascimento(
        NASCE_NO_LEITOR,
        "`None` = vale o par `teclado_emulado`/`teclado_so_no_jogo`, como antes do «Sempre». "
        "«Sempre» é escolha do usuário na Função do teclado, e nada nasce nele.",
        dono="hefesto_dualsense4unix.daemon.subsystems.mouse:trocar_a_tabela_no_jogo",
    ),
    "Profile.meus_toques": Nascimento(
        NASCE_NO_LEITOR,
        "`None` = o controle vibra só pelo que o jogo pede, como sempre. Toque a cada entrada de "
        "quem joga é escolha do usuário, por perfil: ligado sem pedido, todo jogo vibraria a mais.",
        dono="hefesto_dualsense4unix.daemon.subsystems.meus_toques:ajuste_do_perfil",
    ),
    "ProfileMeusToquesConfig.modo": Nascimento(
        E_CONTRATO,
        "«so_o_jogo» é o que o controle sempre fez; os toques só entram por escolha de quem joga.",
    ),
    "ProfileMeusToquesConfig.mistura": Nascimento(
        E_CONTRATO,
        "«maior» (o mais forte dos dois) é a mistura que nunca deixa o jogo mais fraco.",
    ),
    "ProfileMeusToquesConfig.forca": Nascimento(
        E_CONTRATO, "30 % é uma vibração fina, abaixo do que um jogo pede por um golpe."
    ),
    "ProfileMeusToquesConfig.analogicos": Nascimento(
        E_CONTRATO,
        "«movimento» vibra só enquanto o analógico se mexe: parado inclinado, silencia.",
    ),
    "ProfileMeusToquesConfig.botoes": Nascimento(
        E_CONTRATO, "Vale com o modo ligado: o toque do botão é a razão de ligar os meus toques."
    ),
    "ProfileMeusToquesConfig.gatilhos": Nascimento(
        E_CONTRATO, "Vale com o modo ligado; o gatilho com efeito do jogo continua calado."
    ),
    "ProfileMeusToquesConfig.chacoalhar": Nascimento(
        E_CONTRATO, "Vale com o modo ligado e só passa de um limiar de giro."
    ),
    "ProfileMeusToquesConfig.touchpad": Nascimento(
        E_CONTRATO, "O touchpad nasce desligado: o dedo continua só movendo o cursor e o jogo."
    ),
    "ProfileMeusToquesTouchpadConfig.leitura": Nascimento(
        E_CONTRATO, "«desligado»: o touchpad só faz o que sempre fez, nenhum dedo vibra o controle."
    ),
    "ProfileMeusToquesTouchpadConfig.altura": Nascimento(
        E_CONTRATO, "Em cima é forte, como no desenho; vale só com a leitura ligada."
    ),
    "ProfileMeusToquesTouchpadConfig.dedo_parado": Nascimento(
        E_CONTRATO, "O dedo parado segue vibrando; vale só com a leitura ligada."
    ),
    "ProfileMeusToquesTouchpadConfig.deslize_rapido": Nascimento(
        E_CONTRATO, "Um deslize rápido dá um surto curto; vale só com a leitura ligada."
    ),
    "ProfileMeusToquesTouchpadConfig.clique": Nascimento(
        E_CONTRATO, "O clique do touchpad dá um acento nos dois lados; vale com a leitura ligada."
    ),
    "Profile.tabela_no_jogo": Nascimento(
        NASCE_NO_LEITOR,
        "`None` = a tabela só age fora do jogo, como sempre. Ligada por padrão, "
        "a Cruz e o Triângulo clicariam o mouse dentro de todo jogo: a chave é "
        "escolha do usuário, e nada nasce ligado.",
        dono="hefesto_dualsense4unix.daemon.subsystems.mouse:trocar_a_tabela_no_jogo",
    ),
    "Profile.mic": Nascimento(
        NASCE_NO_LEITOR,
        "Seção ausente não cala ninguém: o microfone nasce no ar na chegada "
        "do controle. Ver `ProfileMicConfig.muted`.",
        dono="hefesto_dualsense4unix.integrations.plano_de_radio:microfone_nasce_ligado",
    ),
    "Profile.speaker": Nascimento(
        NASCE_NA_ADOCAO,
        "Seção ausente não toma a posse dos bytes — e não precisa: a adoção "
        "escreve volume e rota. Ver `ProfileSpeakerConfig.rota`.",
        dono="hefesto_dualsense4unix.core.backend_pydualsense:ROTA_PADRAO_DO_SOM",
    ),
    "Profile.mode": Nascimento(
        NASCE_NO_LEITOR,
        "Seção ausente = o modo vigente segue; a máscara e o caminho têm "
        "resolvedores próprios com padrão de fábrica.",
        dono="hefesto_dualsense4unix.daemon.subsystems.external_mask:mascara_efetiva",
    ),
    "Profile.suppress_desktop_emulation": Nascimento(
        NASCE_NO_ESQUEMA,
        "`False` é o estado LIGADO desta linha: o perfil NÃO suprime a "
        "emulação de desktop. O mudo aqui é `True`, e é por isso que o portão "
        "guarda o mudo de cada campo em vez de recusar `False` em bloco.",
    ),
    "Profile.controllers": Nascimento(
        E_CONTRATO,
        "`None` = perfil v1 puro, sem opinião por peça. Semear o mapa "
        "gravaria o MAC de aparelhos que a pessoa nem tem.",
    ),
    "Profile.ponte": Nascimento(
        E_CONTRATO,
        "`None` = **ainda não sei**, e é a distinção entre 'nunca tentei' e "
        "'tentei e funciona' que faz a escada de pontes parar.",
    ),
    "Profile.estilo": Nascimento(
        E_CONTRATO,
        "`None` = nenhum estilo aplicado pelo gesto da aba Perfis. O estilo é "
        "escolha do usuário por perfil, e o motor do tato fica desligado no perfil sem "
        "estilo, como antes de o estilo existir "
        "(O-ESTILO-DO-PERFIL-LIGA-O-MOTOR-DO-TATO-01, 09/10/2026). "
        "Semear um estilo poria o tato de um gênero em todo jogo.",
    ),
    "Profile.receita_do_tato": Nascimento(
        E_CONTRATO,
        "`None` = a receita do estilo inteira. É o desvio campo a campo da "
        "perfil sobre a receita do estilo, e não há desvio a semear.",
    ),
    "Profile.criado_em": Nascimento(
        E_CONTRATO,
        "`None` = perfil de antes das datas. A data de nascimento é o salvar que criou o "
        "arquivo; semear uma data no perfil antigo mostraria um dia que não foi o dele "
        "(O-PERFIL-GUARDA-A-DATA-EM-QUE-NASCEU-E-A-DA-ULTIMA-MUDANCA-01).",
    ),
    "Profile.modificado_em": Nascimento(
        E_CONTRATO,
        "`None` = nenhuma mudança do usuário desde que as datas existem. Só o gesto a põe; o "
        "salvar automático e a semeadura não mexem.",
    ),
    "Profile.alvo": Nascimento(
        E_CONTRATO,
        "`None` = vale o que o `match` já dizia. O alvo é escolha por perfil, e semear um "
        "mandaria o perfil antigo para um lugar que o usuário não escolheu "
        "(A-ABA-PERFIS-DO-TODO-01).",
    ),
    "Profile.evento": Nascimento(
        E_CONTRATO,
        "`None` = nenhum momento escolhido. Só tem sentido com o alvo «eventos»; o "
        "`eventos_do_perfil` do daemon chama três dos sete momentos.",
    ),
    "Profile.nome_do_jogo": Nascimento(
        E_CONTRATO,
        "`None` = o campo «Nome do jogo» mostra o que a regra de janela já diz. É o nome que a "
        "aba Lançadores passou na criação; semear um nome no perfil antigo inventaria um jogo "
        "que o usuário não escolheu.",
    ),
    "Profile.escolhas_de_fabrica": Nascimento(
        E_CONTRATO,
        "`None` = nenhum campo do jogo escolhido igual ao de fábrica: o valor de fábrica "
        "escrito no arquivo denso é a cópia, e o computador vale. É a marca do gesto do "
        "jogo, e semeá-la tornaria escolha o que o usuário nunca escolheu "
        "(D-2611-O-JOGO-MARCA-O-QUE-ESCOLHEU-IGUAL-A-FABRICA).",
    ),
    "Profile.movimento": Nascimento(
        E_CONTRATO,
        "`None` = nenhuma tradução do giro. É ARRANJO, não feature: ligada sem "
        "pedido, a tradução moveria a câmera de todo jogo quando o controle se mexe na "
        "mesa, e no caminho `uhid` — onde o giro nativo já chega — daria DOIS "
        "giros. Ver `ProfileMovimentoConfig`.",
    ),
    "ProfileMovimentoConfig.destino": Nascimento(
        E_CONTRATO,
        "`nenhum` guarda o arranjo e desliga a mira: é o estado que o usuário ESCOLHE "
        "para experimentar sem perder a calibração. A seção só existe por gesto "
        "do usuário; ver `Profile.movimento`.",
    ),
    "ProfileMovimentoConfig.sensibilidade_h": Nascimento(
        E_CONTRATO,
        "Parâmetro do arranjo, não a feature: nasce em 4, o padrão do FICTICIO03, e o "
        "`nenhum` do `destino` é quem desliga. O 0 é o eixo que o usuário apagou.",
    ),
    "ProfileMovimentoConfig.sensibilidade_v": Nascimento(
        E_CONTRATO, "Ver `ProfileMovimentoConfig.sensibilidade_h`."
    ),
    "ProfileMovimentoConfig.inverter_horizontal": Nascimento(
        E_CONTRATO,
        "`False` é o sentido NATURAL do giro, não um desligado: a mira anda nos "
        "dois casos.",
    ),
    "ProfileMovimentoConfig.inverter_vertical": Nascimento(
        E_CONTRATO, "Ver `ProfileMovimentoConfig.inverter_horizontal`."
    ),
    "ProfileMovimentoConfig.zona_morta_graus_s": Nascimento(
        E_CONTRATO,
        "Parâmetro: 3°/s é a deriva do giro parado. Zero seria a mira andando "
        "sozinha com o controle na mesa.",
    ),
    "ProfileMovimentoConfig.velocidade_do_jogo": Nascimento(
        E_CONTRATO,
        "Parâmetro: a velocidade de câmera que o analógico cheio dá no jogo. O `gt=0` "
        "impede a conta sem chão; é ponto de partida, e o jogo tem o seu.",
    ),
    "ProfileMovimentoConfig.piso": Nascimento(
        E_CONTRATO,
        "Parâmetro: a fração do curso em que o jogo começa a ler o analógico. Zero é "
        "válido num jogo sem zona morta; a mira segue andando.",
    ),
    "ProfileMovimentoConfig.ganho_minimo": Nascimento(
        E_CONTRATO,
        "Parâmetro: o fator do ganho nos movimentos lentos; 1 é o ganho de sempre.",
    ),
    "ProfileMovimentoConfig.ganho_maximo": Nascimento(
        E_CONTRATO,
        "Parâmetro: o fator do ganho nos movimentos rápidos. Ver `ganho_minimo`.",
    ),
    "ProfileMovimentoConfig.pixels_por_grau": Nascimento(
        E_CONTRATO, "Parâmetro do cursor (a Navegação) só; o `gt=0` impede o mudo."
    ),
    "ProfileMovimentoConfig.gatilho": Nascimento(
        NASCE_NO_LEITOR,
        "`None` = a mira fica SEMPRE ligada enquanto o destino não é `nenhum` — "
        "o vazio aqui é LIGADO. Um botão escolhido a restringe ao aperto.",
        dono="hefesto_dualsense4unix.daemon.subsystems.gamepad:aplicar_o_movimento",
    ),
    "ProfileMovimentoConfig.toque": Nascimento(
        E_CONTRATO,
        "`nenhum` = o touchpad é o do computador, como sempre foi "
        "(TOUCHPAD-DO-SISTEMA-01). Nascer em `zonas` tiraria o ponteiro do usuário; "
        "em `cursor`, trocaria o dono do cursor sem pedido.",
    ),
    "ProfileMovimentoConfig.mesmo_parado": Nascimento(
        E_CONTRATO,
        "`False` = a mira pausa com o controle largado na mesa "
        "(D-2909-O-CONTROLE-PARADO-NAO-INCLINA). Nascer ligado faria um esbarrão "
        "virar arranque do analógico e roubar a vez de quem joga.",
    ),
    "ProfileMovimentoConfig.lado": Nascimento(
        E_CONTRATO,
        "`analogico_direito` = o lado que o `ligada` sempre cravou. Nascer no "
        "esquerdo trocaria o analógico de todo perfil gravado sem pedido "
        "(O-ANALOGICO-VIRTUAL-E-UM-SO-COM-O-LADO-ESCOLHIDO-01).",
    ),
}


__all__ = [
    "AGUARDA_A_PALAVRA_DO_USUARIO",
    "A_ECONOMIA_EM_CADA_PECA",
    "BRILHO_DAS_LUZES_NA_ECONOMIA",
    "BRILHO_DA_BARRA_NA_ECONOMIA",
    "CHAVE_DO_COMANDO_NO_ARQUIVO",
    "CONFIRMADA_POR_ESCOLHA",
    "CONFIRMADA_POR_GESTO",
    "CONFIRMADA_POR_SILENCIO",
    "E_CONTRATO",
    "E_OBRIGATORIO",
    "E_SECAO",
    "FATOR_DO_GATILHO_NA_ECONOMIA",
    "FORCAS_DO_GATILHO",
    "FRASE_DA_COMUNIDADE_COM_COMANDO",
    "FRASE_DA_COMUNIDADE_COM_ENDERECO",
    "FRASE_DA_COMUNIDADE_ILEGIVEL",
    "FRASE_DA_COMUNIDADE_SEM_JOGO",
    "FRASE_DA_COMUNIDADE_SEM_OBJETO",
    "FRASE_DO_NOME_COM_BARRA",
    "FRASE_DO_NOME_SEM_SLUG",
    "FRASE_DO_NOME_VAZIO",
    "MODOS_DE_GATILHO_SEM_FORCA",
    "MODO_AUTOMATICO",
    "MODO_DE_NASCIMENTO_DO_GATILHO",
    "MODO_PERSONALIZADO",
    "NASCE_NA_ADOCAO",
    "NASCE_NO_ESQUEMA",
    "NASCE_NO_LEITOR",
    "NASCIMENTO_DOS_CAMPOS",
    "PARAMS_DE_NASCIMENTO_DO_GATILHO",
    "PILHA_DAS_FEATURES",
    "POLITICA_DA_VIBRACAO_NA_ECONOMIA",
    "PRIORIDADE_MAXIMA",
    "PRIORIDADE_MINIMA",
    "VERSAO_DO_PERFIL",
    "ControllerMicOverride",
    "ControllerOverrides",
    "ControllerRumbleOverride",
    "ControllerSensoresOverride",
    "LedsConfig",
    "Match",
    "MatchAny",
    "MatchCriteria",
    "MatchManual",
    "Nascimento",
    "PecaDaEconomia",
    "PonteConfirmada",
    "Profile",
    "ProfileCursorConfig",
    "ProfileMicConfig",
    "ProfileMouseConfig",
    "ProfileSpeakerConfig",
    "RumbleConfig",
    "TriggerConfig",
    "TriggersConfig",
    "appid_do_perfil_da_comunidade",
    "classes_de_jogo_conhecidas",
    "com_o_brilho_das_luzes_de",
    "controles_em_economia",
    "decidir_o_modo_da_luz",
    "decidir_o_modo_dos_gatilhos",
    "e_endereco_de_jogo",
    "economia_da_declaracao",
    "economia_da_mesa",
    "economia_vale",
    "gatilho_na_economia",
    "gatilhos_do_perfil_na_economia",
    "gatilhos_na_economia",
    "leds_do_perfil_na_economia",
    "leds_na_economia",
    "mesa_em_economia",
    "normalizar_gamepad_flavor",
    "perfil_declara_modo_de_jogo",
    "perfil_e_de_jogo",
    "perfil_e_regra_de_jogo",
    "perfil_no_modo",
    "ponte_da_comunidade",
    "recusa_do_nome_do_perfil",
    "recusa_do_perfil_da_comunidade",
    "registrar_classes_de_jogo",
    "registrar_declaracao_da_mesa",
    "resolver_teclado_emulado",
    "vibracao_na_economia",
]


HAPTICA_PCT_PADRAO = 75

ESCOLHAS_DE_IMERSAO = (
    "sem_efeito", "do_estilo", "tranco", "batida", "onda", "coice", "pancada_do_lado", "ressoar",
    "ricochete")

HAPTICA_PCT_MAX = 100

HAPTICA_FATOR_MAX = 2.0


def fator_da_haptica(pct: float) -> float:
    """O fator linear de amplitude de um número da barra: o 100 é ``HAPTICA_FATOR_MAX``."""
    return pct / HAPTICA_PCT_MAX * HAPTICA_FATOR_MAX


def pct_do_fator_da_haptica(fator: float) -> int:
    """O número da barra que dá este fator — o inverso de :func:`fator_da_haptica`."""
    return round(fator / HAPTICA_FATOR_MAX * HAPTICA_PCT_MAX)


def pct_da_haptica(rumble: ControllerRumbleOverride | None) -> int:
    """O ganho da háptica por áudio desta peça, de 0 a 100 — o padrão sem opinião."""
    if rumble is None or rumble.haptica is None:
        return HAPTICA_PCT_PADRAO
    return int(rumble.haptica)


def pcts_da_haptica_dos_controles(
    controllers: dict[str, ControllerOverrides] | None,
) -> dict[str, int]:
    """``{uniq: haptica}`` de toda peça do perfil que ESCREVEU o campo."""
    fora: dict[str, int] = {}
    for uniq, cfg in (controllers or {}).items():
        rumble = getattr(cfg, "rumble", None)
        if rumble is None or "haptica" not in rumble.model_fields_set:
            continue
        fora[uniq] = pct_da_haptica(rumble)
    return fora


def rumble_com_a_forca(
    antes: ControllerRumbleOverride | None,
    policy: str | None,
    custom_mult: float | None = None,
) -> ControllerRumbleOverride | None:
    """A seção ``rumble`` de UMA peça com só a força trocada; ``None`` se nada mais sobra.

    As barras e os dois efeitos ficam: a força é um campo, e as escolhas são outros. ``policy``
    ``None`` apaga a força (segue o global); ``custom_mult`` só vale com ``policy='custom'``.
    """
    campos: dict[str, Any] = (
        antes.model_dump(exclude_unset=True) if antes is not None else {}
    )
    campos.pop("policy", None)
    campos.pop("custom_mult", None)
    if policy is not None:
        campos["policy"] = policy
        if policy == "custom":
            campos["custom_mult"] = custom_mult
    return ControllerRumbleOverride.model_validate(campos) if campos else None




NASCIMENTO_DOS_CAMPOS["TriggersConfig.intensidade"] = Nascimento(
    E_CONTRATO,
    "`None` = 100%: o firmware sem o byte de atenuação e o efeito sem reforço. Só o trilho "
    "da 03 escreve, por controle (A-INTENSIDADE-DA-VIBRACAO-E-DO-GATILHO-SAI-DO-FIRMWARE-"
    "COMO-NO-PS5-01); não é feature que nasce muda.",
)


def a_mascara_de_cada_controle_no_modo(data: dict[str, Any]) -> dict[str, Any]:
    """O perfil cru sem ``controllers.*.mascara``, com o modo que a máscara deixa.

    A mesma regra da leitura (:meth:`Profile._a_mascara_de_cada_controle_vira_o_modo`), para a
    migração em disco (``loader.todo_perfil_no_formato_da_aba_jogar``) gravar o que a leitura
    já via. Perfil sem a chave volta o mesmo objeto.
    """
    novo: dict[str, Any] = Profile._a_mascara_de_cada_controle_vira_o_modo(data)  # type: ignore[operator]
    return novo


PREFIXO_DO_MODO_DA_EXTENSAO = "extensao:"
_MODO_DA_EXTENSAO = re.compile(
    "^" + re.escape(PREFIXO_DO_MODO_DA_EXTENSAO) + r"[a-z0-9][a-z0-9_-]{0,31}$")


def extensao_do_modo(modo: object) -> str | None:
    """O id da extensão de um modo de extensão; ``None`` para os dois modos fixos."""
    if isinstance(modo, str) and _MODO_DA_EXTENSAO.match(modo):
        return modo[len(PREFIXO_DO_MODO_DA_EXTENSAO):]
    return None


def modo_que_vale(modo: str | None, vivas: frozenset[str]) -> str | None:
    """O modo de uma seção diante das extensões vivas: a extensão fora devolve o efeito fixo."""
    dona = extensao_do_modo(modo)
    if dona is None:
        return modo
    return modo if dona in vivas else MODO_PERSONALIZADO


def _controles_no_modo(profile: Profile, vivas: frozenset[str]) -> Profile:
    """O controle que escreve por cima o modo de uma extensão viva tem o gatilho e a luz fixos
    calados só nele; o perfil inteiro calado já os calou."""
    controles = dict(profile.controllers or {})
    mexeu = False
    for chave, dele in controles.items():
        gatilhos, luz = dele.triggers, dele.leds
        if (gatilhos is not None and not secao_calada(profile.triggers.modo, vivas)
                and da_extensao_viva(gatilhos.modo, vivas)):
            dele = dele.model_copy(update={"triggers": TriggersConfig(
                left=_sem_efeito(), right=_sem_efeito(), modo=gatilhos.modo,
                intensidade=gatilhos.intensidade)})
        if (luz is not None and not secao_calada(profile.leds.modo, vivas)
                and da_extensao_viva(luz.modo, vivas)):
            dele = dele.model_copy(update={"leds": _leds_sem_a_cor(luz)})
        if dele is not controles[chave]:
            controles[chave] = dele
            mexeu = True
    return profile.model_copy(update={"controllers": controles}) if mexeu else profile


def da_extensao_viva(modo: str | None, vivas: frozenset[str]) -> bool:
    """O modo é o de uma extensão que está viva agora."""
    return extensao_do_modo(modo_que_vale(modo, vivas)) is not None


def secao_calada(modo: str | None, vivas: frozenset[str]) -> bool:
    """O efeito fixo da seção fica de fora: no Automático e no modo de uma extensão viva."""
    vale = modo_que_vale(modo, vivas)
    return vale == MODO_AUTOMATICO or extensao_do_modo(vale) is not None
