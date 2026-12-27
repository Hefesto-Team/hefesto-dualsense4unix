from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace

from hefesto_dualsense4unix.integrations.censo_do_barramento import (
    Aparelho,
    Censo,
    cadeia_de_hubs,
)
from hefesto_dualsense4unix.integrations.entradas_do_gabinete import (
    Furo,
    NoDeEntrada,
    furos,
)
from hefesto_dualsense4unix.integrations.mesa_de_radio import irradia
from hefesto_dualsense4unix.integrations.portas_do_barramento import (
    hubs_do_mesmo_plastico,
)
from hefesto_dualsense4unix.utils.lugar import caminho_do_no
from hefesto_dualsense4unix.utils.rotulo_da_entrada import com_artigo, na_frase

MEDIDO_AQUI = "medido-aqui"

DERIVADO_DA_CONTA = "derivado-da-conta"

ESPECIFICACAO_DE_TERCEIRO = "especificacao-de-terceiro"

SELOS = (MEDIDO_AQUI, DERIVADO_DA_CONTA, ESPECIFICACAO_DE_TERCEIRO)

TEXTO_DO_SELO = {
    MEDIDO_AQUI: "medido aqui",
    DERIVADO_DA_CONTA: "derivado da conta",
    ESPECIFICACAO_DE_TERCEIRO: "especificação de terceiro",
}


NAO_MEDI = "Não medi o ganho nesta máquina."

NAO_DECLARADO = "Para saber qual, use o «Mapear entradas»."

SEM_DESTINO = "Não achei entrada livre para onde mandar."


VELOCIDADE_LARGA_MBPS = 5000.0

_CLASSE_BLUETOOTH = ("e0", "01", "01")

_CLASSE_TECLADO = ("03", "01", "01")

ENCAIXE_DE_GENTE = "hotplug"

R1_RADIO_LARGO_NO_MESMO_HUB = "radio_largo_no_mesmo_hub"
R2_DOIS_RADIOS_COLADOS = "dois_radios_colados"
R3_DONGLE_ATRAS_DE_HUB = "dongle_atras_de_hub"
R4_TECLADO_SO_NO_HUB = "teclado_so_no_hub"
R5_DONGLE_DORME = "dongle_dorme"
R6_ENTRADA_RECLAMOU_DE_CORRENTE = "entrada_reclamou_de_corrente"


@dataclass(frozen=True)
class Linha:
    texto: str
    selo: str
    fonte: str = ""

    def como_dicionario(self) -> dict[str, object]:
        return {"texto": self.texto, "selo": self.selo, "fonte": self.fonte}


@dataclass(frozen=True)
class Identidade:
    vid: str = ""
    pid: str = ""
    caminho: str = ""
    ambigua: bool = False


@dataclass(frozen=True)
class Ordem:
    chave: str
    acao: str
    o_que_eu_vi: Linha
    por_que_importa: Linha
    ganho_esperado: Linha
    alvo: Identidade = field(default_factory=Identidade)
    arranjo: str = ""
    destino: str = ""

    @property
    def tem_acao(self) -> bool:
        return bool(self.acao)

    @property
    def linhas(self) -> tuple[Linha, Linha, Linha]:
        return (self.o_que_eu_vi, self.por_que_importa, self.ganho_esperado)

    def como_dicionario(self) -> dict[str, object]:
        return {
            "chave": self.chave,
            "acao": self.acao,
            "o_que_eu_vi": self.o_que_eu_vi.como_dicionario(),
            "por_que_importa": self.por_que_importa.como_dicionario(),
            "ganho_esperado": self.ganho_esperado.como_dicionario(),
            "arranjo": self.arranjo,
            "destino": self.destino,
        }


@dataclass(frozen=True)
class Leitura:
    censo: Censo = field(default_factory=Censo)
    entradas: tuple[NoDeEntrada, ...] = ()
    vizinhas: tuple[tuple[str, str], ...] = ()
    ocupante_da_entrada: Mapping[str, str] = field(default_factory=dict)
    entradas_livres_declaradas: tuple[str, ...] = ()
    nomes_declarados: Mapping[str, str] = field(default_factory=dict)
    tipos_declarados: Mapping[str, str] = field(default_factory=dict)
    nomes_das_entradas: Mapping[str, str] = field(default_factory=dict)
    entradas_esticadas: tuple[str, ...] = ()
    bateria: bool = False


def mesmo_hub_fisico(
    leitura: Leitura, primeiro: Aparelho, segundo: Aparelho
) -> bool:
    classes = hubs_do_mesmo_plastico(leitura.entradas)
    de_um = _plastico_dos_hubs(leitura.censo, primeiro, classes)
    de_outro = _plastico_dos_hubs(leitura.censo, segundo, classes)
    return bool(de_um & de_outro)


def _plastico_dos_hubs(
    censo: Censo, aparelho: Aparelho, classes: Mapping[str, frozenset[str]]
) -> set[str]:
    por_no = {a.no: a for a in censo.aparelhos}
    saida: set[str] = set()
    for no in cadeia_de_hubs(censo, aparelho.no):
        hub = por_no.get(no)
        if hub is None:
            continue
        nome = hub.nome_do_kernel
        saida |= classes.get(nome, frozenset({nome}))
    return saida


def radios_largos_por_adaptador(leitura: Leitura) -> list[tuple[Aparelho, Aparelho]]:
    largos = [
        aparelho
        for aparelho in leitura.censo.conectados()
        if aparelho.velocidade_mbps >= VELOCIDADE_LARGA_MBPS
        and not aparelho.e_hub
        and not _e_bluetooth(aparelho)
    ]
    adaptadores = _bluetooth_do_censo(leitura.censo)
    return [
        (largo, dongle)
        for largo in largos
        for dongle in adaptadores
        if mesmo_hub_fisico(leitura, largo, dongle)
    ]


def radio_largo_no_mesmo_hub(leitura: Leitura) -> Ordem | None:
    pares = radios_largos_por_adaptador(leitura)
    if not pares:
        return None
    alvo, _acusador = next((par for par in pares if not par[0].soldado), pares[0])
    livres = _livres_para(leitura, alvo)
    destino = _destino_declarado(leitura, livres)
    nome = _nome_do_aparelho(leitura, alvo)
    return Ordem(
        chave=R1_RADIO_LARGO_NO_MESMO_HUB,
        acao=_acao(f"Mova {nome}", len(livres), destino, bool(leitura.ocupante_da_entrada),
                   leitura.nomes_das_entradas),
        o_que_eu_vi=Linha(
            texto=(
                f"{_com_maiuscula(nome)} ({_velocidade(alvo.velocidade_mbps)}) "
                "divide o hub com "
                + _plural(
                    len(pares),
                    "um adaptador BT",
                    f"{len(pares)} adaptadores BT",
                )
                + "."
            ),
            selo=MEDIDO_AQUI,
        ),
        por_que_importa=Linha(
            texto=(
                "USB 3.0 emite ruído bem em cima da faixa de 2,4 GHz, que é a "
                "faixa dos controles."
            ),
            selo=ESPECIFICACAO_DE_TERCEIRO,
            fonte="docs/protocol/usb3-e-o-radio.md",
        ),
        ganho_esperado=Linha(
            texto=_ganho_nao_medido(alvo, livres), selo=DERIVADO_DA_CONTA,
        ),
        alvo=_identidade_de(leitura, alvo),
        arranjo=_assinatura(pares),
        destino=destino if livres else "",
    )


def dois_radios_colados(leitura: Leitura) -> Ordem | None:
    acusados = [
        (primeira, segunda)
        for primeira, segunda in leitura.vizinhas
        if _irradia(leitura, primeira) and _irradia(leitura, segunda)
    ]
    if not acusados:
        return None
    primeira, segunda = acusados[0]
    ocupante = leitura.ocupante_da_entrada
    caminhos = [
        (ocupante.get(um, ""), ocupante.get(outro, ""))
        for um, outro in acusados
    ]
    return Ordem(
        chave=R2_DOIS_RADIOS_COLADOS,
        acao="Mude um dos dois para uma entrada mais longe",
        o_que_eu_vi=Linha(
            texto=(
                f"{_a_entrada(leitura, primeira, maiuscula=True)} e "
                f"{_a_entrada(leitura, segunda)}, coladas, têm dois "
                "rádios de 2,4 GHz."
            ),
            selo=MEDIDO_AQUI,
        ),
        por_que_importa=Linha(
            texto=(
                "Rádio ao lado de rádio é a vizinhança que mais atrapalha o "
                "controle."
            ),
            selo=DERIVADO_DA_CONTA,
        ),
        ganho_esperado=Linha(texto=NAO_MEDI, selo=DERIVADO_DA_CONTA),
        alvo=_identidade_do_caminho(
            leitura, leitura.ocupante_da_entrada.get(primeira, "")
        ),
        arranjo=_assinatura_de_caminhos(caminhos),
        destino=_destino_declarado(leitura, _furos_livres(leitura)),
    )


def dongle_atras_de_hub(leitura: Leitura) -> Ordem | None:
    atras = [
        aparelho
        for aparelho in _bluetooth_do_censo(leitura.censo)
        if aparelho.atras_de_hub and not _na_ponta_do_extensor(leitura, aparelho)
    ]
    if not atras:
        return None
    total = len(_bluetooth_do_censo(leitura.censo))
    alvo = _o_que_a_mao_alcanca(atras)
    livres = _livres_para(leitura, alvo)
    destino = _destino_declarado(leitura, livres)
    velocidade = _velocidade_do_hub(leitura.censo, alvo)
    return Ordem(
        chave=R3_DONGLE_ATRAS_DE_HUB,
        acao=_acao("Leve um dos adaptadores Bluetooth", len(livres), destino,
                   bool(leitura.ocupante_da_entrada), leitura.nomes_das_entradas),
        o_que_eu_vi=Linha(
            texto=(
                f"{len(atras)} de {total} "
                + _plural(
                    total,
                    "adaptador BT passa",
                    "adaptadores BT passam",
                )
                + " por um hub."
            ),
            selo=MEDIDO_AQUI,
        ),
        por_que_importa=Linha(
            texto=(
                "Tudo que passa pelo hub divide o mesmo caminho de "
                f"{_velocidade(velocidade)} com o que mais estiver lá."
                if velocidade
                else (
                    "Tudo que passa pelo hub divide o mesmo caminho com o que "
                    "mais estiver lá."
                )
            ),
            selo=MEDIDO_AQUI,
        ),
        ganho_esperado=Linha(
            texto=_ganho_nao_medido(alvo, livres), selo=DERIVADO_DA_CONTA,
        ),
        alvo=_identidade_de(leitura, alvo),
        arranjo=_assinatura_de_caminhos(
            [(aparelho.nome_do_kernel, "") for aparelho in atras]
        ),
        destino=destino if livres else "",
    )


def teclado_so_no_hub(leitura: Leitura) -> Ordem | None:
    teclados = [
        aparelho
        for aparelho in leitura.censo.conectados()
        if _classe_de(aparelho) == _CLASSE_TECLADO
    ]
    if leitura.censo.teclados_fora_do_usb:
        return None
    if not teclados or any(not t.atras_de_hub or t.soldado for t in teclados):
        return None
    alvo = teclados[0]
    livres = _livres_para(leitura, alvo)
    destino = _destino_declarado(leitura, livres)
    return Ordem(
        chave=R4_TECLADO_SO_NO_HUB,
        acao=_acao("Leve um teclado", len(livres), destino, bool(leitura.ocupante_da_entrada),
                   leitura.nomes_das_entradas),
        o_que_eu_vi=Linha(
            texto=(
                _plural(
                    len(teclados),
                    "O único teclado da casa depende",
                    "Todos os teclados da casa dependem",
                )
                + " do hub."
            ),
            selo=MEDIDO_AQUI,
        ),
        por_que_importa=Linha(
            texto=(
                "Se o hub sair da tomada, você fica sem teclado antes de o "
                "Linux abrir."
            ),
            selo=DERIVADO_DA_CONTA,
        ),
        ganho_esperado=Linha(
            texto=(
                "Isto não muda o rádio; é sobre você conseguir ligar o "
                "computador."
            ),
            selo=DERIVADO_DA_CONTA,
        ),
        alvo=_identidade_de(leitura, alvo),
        arranjo=_assinatura_de_caminhos(
            [(teclado.nome_do_kernel, "") for teclado in teclados]
        ),
        destino=destino if livres else "",
    )


def dongle_dorme(leitura: Leitura) -> Ordem | None:
    if leitura.bateria:
        return None
    dormindo = [
        aparelho
        for aparelho in leitura.censo.conectados()
        if _e_bluetooth(aparelho) and aparelho.energia.controle == "auto"
    ]
    if not dormindo:
        return None
    alvo = dormindo[0]
    return Ordem(
        chave=R5_DONGLE_DORME,
        acao="Rode a instalação do Hefesto de novo: a regra entra por padrão",
        o_que_eu_vi=Linha(
            texto=(
                _plural(
                    len(dormindo),
                    "Um adaptador BT está",
                    f"{len(dormindo)} adaptadores BT estão",
                )
                + " com a economia de energia ligada."
            ),
            selo=MEDIDO_AQUI,
        ),
        por_que_importa=Linha(
            texto=(
                "O sistema pode desligar o adaptador para poupar energia, e aí "
                "o controle cai sozinho no meio do jogo."
            ),
            selo=DERIVADO_DA_CONTA,
        ),
        ganho_esperado=Linha(texto=NAO_MEDI, selo=DERIVADO_DA_CONTA),
        alvo=_identidade_de(leitura, alvo),
        arranjo=_assinatura_de_caminhos(
            [(aparelho.nome_do_kernel, "") for aparelho in dormindo]
        ),
        destino="",
    )


def entrada_reclamou_de_corrente(leitura: Leitura) -> Ordem | None:
    reclamaram = [
        aparelho
        for aparelho in leitura.censo.conectados()
        if _e_bluetooth(aparelho) and (aparelho.energia.excesso_de_corrente or 0) > 0
    ]
    if not reclamaram:
        return None
    alvo = _o_que_a_mao_alcanca(reclamaram)
    livres = _livres_para(leitura, alvo)
    destino = _destino_declarado(leitura, livres)
    return Ordem(
        chave=R6_ENTRADA_RECLAMOU_DE_CORRENTE,
        acao=_acao("Leve esse adaptador", len(livres), destino,
                   bool(leitura.ocupante_da_entrada), leitura.nomes_das_entradas),
        o_que_eu_vi=Linha(
            texto=(
                "A entrada de "
                + _plural(
                    len(reclamaram),
                    "um adaptador BT",
                    f"{len(reclamaram)} adaptadores BT",
                )
                + " já acusou excesso de corrente."
            ),
            selo=MEDIDO_AQUI,
        ),
        por_que_importa=Linha(
            texto="Entrada que corta a corrente derruba o aparelho sem aviso.",
            selo=DERIVADO_DA_CONTA,
        ),
        ganho_esperado=Linha(
            texto=_ganho_nao_medido(alvo, livres), selo=DERIVADO_DA_CONTA,
        ),
        alvo=_identidade_de(leitura, alvo),
        arranjo=_assinatura_de_caminhos(
            [(aparelho.nome_do_kernel, "") for aparelho in reclamaram]
        ),
        destino=destino if livres else "",
    )


REGRAS: tuple[Callable[[Leitura], Ordem | None], ...] = (
    radio_largo_no_mesmo_hub,
    dois_radios_colados,
    dongle_atras_de_hub,
    dongle_dorme,
    entrada_reclamou_de_corrente,
    teclado_so_no_hub,
)


def catalogo(leitura: Leitura) -> tuple[Ordem, ...]:
    achadas: list[Ordem] = []
    for regra in REGRAS:
        ordem = regra(leitura)
        if ordem is None:
            continue
        achadas.append(ordem)
        if ordem.destino:
            leitura = replace(leitura, entradas_livres_declaradas=tuple(
                n for n in leitura.entradas_livres_declaradas if n != ordem.destino))
    return tuple(achadas)


def ordens_novas(
    ordens: Sequence[Ordem], dispensadas: Mapping[str, str]
) -> tuple[Ordem, ...]:
    return tuple(
        ordem
        for ordem in ordens
        if not ordem.arranjo or dispensadas.get(ordem.chave) != ordem.arranjo
    )


def ordens_caladas(
    ordens: Sequence[Ordem], dispensadas: Mapping[str, str]
) -> tuple[Ordem, ...]:
    return tuple(
        ordem
        for ordem in ordens
        if ordem.arranjo and dispensadas.get(ordem.chave) == ordem.arranjo
    )


TOPO_HA_ORDENS = "ha_ordens"

TOPO_NADA_A_MUDAR = "nada_a_mudar"

TOPO_ALGUMA_NAO_SOUBE = "alguma_nao_soube"

TOPO_NADA_NOVO = "nada_novo"


@dataclass(frozen=True)
class Cabecalho:
    chave: str
    texto: str
    estado: str
    botao: str = ""


def cabecalho(
    *,
    ordens: Sequence[Ordem],
    conferidas: int,
    sem_resposta: int,
    dispensadas: int,
) -> Cabecalho:
    if ordens:
        return Cabecalho(
            chave=TOPO_HA_ORDENS,
            texto=f"{len(ordens)} "
            + _plural(
                len(ordens), "mudança recomendada", "mudanças recomendadas"
            ),
            estado="atencao",
        )
    if sem_resposta:
        return Cabecalho(
            chave=TOPO_ALGUMA_NAO_SOUBE,
            texto=(
                f"Conferi {conferidas} "
                + _plural(conferidas, "coisa", "coisas")
                + f"; {sem_resposta} não "
                + _plural(sem_resposta, "deu", "deram")
                + " resposta."
            ),
            estado="nao_sei",
            botao="Ver quais",
        )
    if dispensadas:
        return Cabecalho(
            chave=TOPO_NADA_NOVO,
            texto=(
                f"Nada novo. {dispensadas} "
                + _plural(dispensadas, "recomendação", "recomendações")
                + " você dispensou."
            ),
            estado="certo",
            botao="Ver",
        )
    return Cabecalho(
        chave=TOPO_NADA_A_MUDAR,
        texto=(
            f"Nada a mudar. Conferi {conferidas} "
            + _plural(conferidas, "coisa", "coisas")
            + " agora."
        ),
        estado="certo",
        botao="Ver o que conferi",
    )


def _classe_de(aparelho: Aparelho) -> tuple[str, str, str]:
    return (aparelho.classe, aparelho.subclasse, aparelho.protocolo)


def _e_bluetooth(aparelho: Aparelho) -> bool:
    return _classe_de(aparelho) == _CLASSE_BLUETOOTH


def _bluetooth_do_censo(censo: Censo) -> tuple[Aparelho, ...]:
    return tuple(a for a in censo.conectados() if _e_bluetooth(a))


def _na_ponta_do_extensor(leitura: Leitura, aparelho: Aparelho) -> bool:
    return any(
        leitura.ocupante_da_entrada.get(numero) == aparelho.nome_do_kernel
        for numero in leitura.entradas_esticadas
    )


def _irradia(leitura: Leitura, numero: str) -> bool:
    caminho = leitura.ocupante_da_entrada.get(numero, "")
    if not caminho:
        return False
    for aparelho in leitura.censo.conectados():
        if aparelho.nome_do_kernel != caminho:
            continue
        return irradia(
            bluetooth=_e_bluetooth(aparelho),
            ligado_como=aparelho.ligado_como,
            tipo_declarado=leitura.tipos_declarados.get(f"{aparelho.vid}:{aparelho.pid}", ""),
        )
    return False


SEM_NOME = "um aparelho sem nome"


def _nome_do_aparelho(leitura: Leitura, aparelho: Aparelho) -> str:
    nome = leitura.nomes_declarados.get(f"{aparelho.vid}:{aparelho.pid}", "").strip()
    return nome or SEM_NOME


def _com_maiuscula(texto: str) -> str:
    return texto[:1].upper() + texto[1:] if texto else texto


def _identidade_de(leitura: Leitura, aparelho: Aparelho) -> Identidade:
    return _identidade_do_caminho(leitura, aparelho.nome_do_kernel)


def _identidade_do_caminho(leitura: Leitura, caminho: str) -> Identidade:
    for aparelho in leitura.censo.conectados():
        if aparelho.nome_do_kernel != caminho:
            continue
        iguais = sum(
            1
            for outro in leitura.censo.conectados()
            if (outro.vid, outro.pid) == (aparelho.vid, aparelho.pid)
        )
        return Identidade(
            vid=aparelho.vid,
            pid=aparelho.pid,
            caminho=caminho,
            ambigua=iguais > 1,
        )
    return Identidade(caminho=caminho)


def _velocidade_do_hub(censo: Censo, aparelho: Aparelho) -> float:
    por_no = {a.no: a for a in censo.aparelhos}
    pai = por_no.get(aparelho.pai)
    return pai.velocidade_mbps if pai is not None else 0.0


def _furos_livres(leitura: Leitura) -> tuple[Furo, ...]:
    return tuple(
        furo
        for furo in furos(leitura.entradas)
        if furo.vazio and furo.tipo_de_encaixe == ENCAIXE_DE_GENTE
    )


def _o_que_a_mao_alcanca(aparelhos: Sequence[Aparelho]) -> Aparelho:
    return next((a for a in aparelhos if not a.soldado), aparelhos[0])


def _livres_para(leitura: Leitura, alvo: Aparelho) -> tuple[Furo, ...]:
    if alvo.soldado:
        return ()
    return _livres_fora_da_controladora(leitura, alvo.controlador_pci)


def _ganho_nao_medido(alvo: Aparelho, livres: Sequence[Furo]) -> str:
    if livres or alvo.soldado:
        return NAO_MEDI
    return f"{NAO_MEDI} {SEM_DESTINO}"


def _livres_fora_da_controladora(
    leitura: Leitura, controlador_pci: str
) -> tuple[Furo, ...]:
    if not controlador_pci:
        return ()
    controlador_por_hub = {
        barramento.nome_do_kernel: barramento.controlador_pci
        for barramento in leitura.censo.barramentos
    } | {
        aparelho.nome_do_kernel: aparelho.controlador_pci
        for aparelho in leitura.censo.aparelhos
    }
    achados: list[Furo] = []
    for furo in _furos_livres(leitura):
        controladores = {
            controlador_por_hub.get(no.hub, "") for no in furo.entradas
        }
        if controlador_pci in controladores:
            continue
        achados.append(furo)
    return tuple(achados)


def _destino_declarado(leitura: Leitura, livres: Sequence[Furo]) -> str:
    caminhos = {caminho_do_no(no) for furo in livres for no in furo.nos} - {""}
    sem_lugar = ""
    for numero in leitura.entradas_livres_declaradas:
        caminho = leitura.ocupante_da_entrada.get(numero, "")
        if caminho in caminhos:
            return numero
        if not caminho and not sem_lugar:
            sem_lugar = numero
    return sem_lugar


def _a_entrada(leitura: Leitura, numero: str, *, maiuscula: bool = False) -> str:
    return com_artigo(
        na_frase(numero, leitura.nomes_das_entradas.get(numero)), maiuscula=maiuscula
    )


def _acao(
    verbo: str,
    quantos_livres: int,
    destino: str,
    desenhou: bool = False,
    nomes: Mapping[str, str] | None = None,
) -> str:
    if not quantos_livres:
        return ""
    if destino:
        return f"{verbo} para {com_artigo(na_frase(destino, (nomes or {}).get(destino)))}"
    if desenhou:
        return f"{verbo} para uma entrada de outra controladora"
    return (
        f"{verbo} para outra entrada — há {quantos_livres} "
        + _plural(quantos_livres, "livre", "livres")
        + f". {NAO_DECLARADO}"
    )


def _assinatura(pares: Sequence[tuple[Aparelho, Aparelho]]) -> str:
    return _assinatura_de_caminhos(
        [(alvo.nome_do_kernel, acusador.nome_do_kernel) for alvo, acusador in pares]
    )


def _assinatura_de_caminhos(pares: Iterable[tuple[str, str]]) -> str:
    partes = sorted(
        "|".join(parte for parte in par if parte) for par in pares
    )
    return " ".join(parte for parte in partes if parte)


def _velocidade(mbps: float) -> str:
    if mbps >= 1000:
        gbps = mbps / 1000
        inteiro = int(gbps)
        return f"{inteiro} Gbps" if gbps == inteiro else f"{gbps:.1f} Gbps"
    return f"{int(mbps)} Mb/s"


def _plural(quantos: int, singular: str, plural: str) -> str:
    return singular if quantos == 1 else plural


__all__ = [
    "DERIVADO_DA_CONTA",
    "ESPECIFICACAO_DE_TERCEIRO",
    "MEDIDO_AQUI",
    "NAO_DECLARADO",
    "NAO_MEDI",
    "SELOS",
    "TEXTO_DO_SELO",
    "Cabecalho",
    "Identidade",
    "Leitura",
    "Linha",
    "Ordem",
    "cabecalho",
    "catalogo",
    "mesmo_hub_fisico",
    "ordens_caladas",
    "ordens_novas",
]
