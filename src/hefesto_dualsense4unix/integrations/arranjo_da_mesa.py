"""arranjo_da_mesa.py — o motor que decide o arranjo da mesa.

Porte para Python do motor que existia só em JavaScript, dentro de
``mockup/mapa-das-portas.html`` —
1058 linhas de lógica, testadas em 29 estados pela ``fumaca.js`` e em nenhuma
linha do produto. Sprint ``MOTOR-DO-ARRANJO-01``.

O MODELO, E ELE É A VIRADA
---------------------------

O mapa **não** guarda *"a entrada 9 tem um Bluetooth"*. Guarda *"a entrada 9 **é**
o caminho ``3-1.2``"*::

    mapa     : entrada -> caminho de barramento   (declarado UMA vez)
    leitura  : aparelho -> caminho                (medido AGORA, do sysfs)
    alocação : entrada -> aparelho                (DERIVADO: junta os dois)

Quando alguém troca um aparelho de lugar, o **caminho** muda e o **serial** não.
Com o modelo antigo o mapa passava a mentir; com este, o produto reconhece
sozinho quem foi para onde, sem a pessoa declarar nada de novo.

O QUE ESTE MÓDULO NÃO FAZ
--------------------------

**Não lê nada.** Sem GTK, sem IPC, sem ``/dev``, sem ``/sys``, sem
``subprocess``, sem rede. Quem lê o barramento é ``integrations/mesa_de_radio.py``
e ``integrations/censo_do_barramento.py``; este módulo recebe a leitura e o mapa
como argumento e devolve estrutura. É isso que o torna testável sem hardware —
e é a única razão de a equivalência com o mockup ser demonstrável.

A única coisa que ele importa do produto são as **constantes medidas do rádio**,
de ``integrations/radio_da_mesa.py`` (§10). As constantes moravam aqui copiadas e
arredondadas, e essa cópia era a segunda verdade que a casa mais paga para
matar; ver a nota da D-OS-NUMEROS-DO-RADIO-TEM-UM-DONO-SO no §10.

AS DUAS REGRAS QUE SALVAM A CREDIBILIDADE
------------------------------------------

1. **Ficar parado vale bônus** (``Opcoes.bonus_parado``, ``+1`` por omissão): só
   desempata, nunca vence uma escolha melhor.
2. **Intercambiável não troca com o irmão**: dois aparelhos de mesma classe e
   mesmo modelo não trocam de lugar entre si — o conjunto de entradas é o mesmo
   e cada troca evitada é um movimento a menos.

Sem as duas, o plano mandava movimentos inúteis. A mordida das duas está em
``tests/unit/test_arranjo_invariantes.py``, que arranca uma de cada vez e conta.

O QUE SE PERDE SAI EM PALAVRA, NUNCA EM PONTOS
-----------------------------------------------

``consequencias()`` devolve frases. *"437 pontos pior"* não diz nada a ninguém;
*"os dongles ficam abaixo da cabeça"* diz.
``qualidade()`` existe só para ordenar variantes entre si e **não vai para a
tela**.

DIVERGÊNCIAS DECLARADAS ENTRE ESTE PORTE E O MOCKUP
-----------------------------------------------------

Todas são generalizações que dão a MESMA saída em todos os cenários medidos:

* o mockup acha o Wi-Fi e o hub pelo ``id`` literal ``"wifi"``/``"hub"``; aqui
  eles saem pela **classe**, que é o que o censo do barramento entrega;
* ``julgar()`` e ``planejar()`` recebem o estado por argumento em vez de lê-lo
  de variável de módulo;
* onde o mockup estouraria (entrada do mapa que não existe em face nenhuma), o
  porte trata como *"não tem entrada de hoje"*.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from hefesto_dualsense4unix.integrations.radio_da_mesa import (
    HZ_AUDIO_COM_MIC,
    HZ_INPUT_COM_MIC,
    HZ_INPUT_SEM_MIC,
    SLOTS_POR_RELATORIO,
    SLOTS_POR_SEGUNDO,
)
from hefesto_dualsense4unix.utils.rotulo_da_entrada import com_artigo, na_frase, rotulo

Mapa = Mapping[str, str]
Leitura = Mapping[str, str]

SELO_MEDIDO = "medido"
SELO_DERIVADO = "derivado"
SELO_ESPEC = "espec"

CLASSES_DE_RADIO = frozenset({"bt", "wifi", "teclado", "mouse"})

FRASE_DA_ALTURA: Mapping[str, str] = {
    "acima": "acima da cabeça, como você disse",
    "abaixo": "abaixo da cabeça, como você disse",
}
FRASE_SEM_ALTURA = "entrada direta"

ORDEM_DE_DECISAO = ("hub", "teclado", "wifi", "bt", "mouse", "webcam")


@dataclass(frozen=True)
class Aparelho:
    """Um aparelho da mesa, como o censo do barramento o entrega.

    ``usb`` é a velocidade que o aparelho alcança: ``3`` lido a 5 Gbps, ``2`` lido abaixo numa
    entrada USB 3, ``None`` quando não se sabe (o enlace numa entrada USB 2 esconde o USB 3).
    """

    id: str
    tipo: str
    nome: str
    classe: str
    usb: int | None = None


@dataclass(frozen=True)
class Entrada:
    """Uma entrada USB do gabinete ou do hub, como quem usa a numerou na foto."""

    n: str
    usb: int
    onde: str
    par: str | None = None
    pos: int | None = None
    esticada: bool = False
    filho: Entrada | None = None


@dataclass(frozen=True)
class Face:
    """Uma face do gabinete (frente, traseira) ou o hub."""

    nome: str
    regiao: str
    entradas: tuple[Entrada, ...]
    perto: bool = False
    alto: bool = False


@dataclass(frozen=True)
class Mesa:
    """Tudo que o motor precisa saber, e nada que ele precise ir buscar."""

    aparelhos: tuple[Aparelho, ...]
    faces: tuple[Face, ...]
    mapa: Mapa
    leitura: Leitura
    nomes: Mapping[str, str] = field(default_factory=dict)
    altura: str | None = None

    def na_frase(self, numero: str | None) -> str:
        """A entrada no meio da frase, pelo dono: «Entrada 3», ou «entrada Meio» com nome."""
        return na_frase(numero, self.nomes.get(numero) if numero else None)


@dataclass(frozen=True)
class Opcoes:
    """A restrição de uma variante. ``proibir`` recusa uma entrada inteira."""

    bonus_parado: int = 1
    proibir: Callable[[Entrada], bool] | None = None


@dataclass(frozen=True)
class Razao:
    """Um porquê, com o grau de quem o afirma."""

    selo: str
    texto: str


@dataclass(frozen=True)
class Contexto:
    """O que a entrada não sabe sozinha: a face, o vizinho e o hub."""

    perto: bool
    vizinho_radio: bool
    superspeed_no_hub: bool
    altura: str | None = None
    wifi_superspeed: bool = False


@dataclass(frozen=True)
class Regra:
    """Uma linha da tabela de notas."""

    n: int
    quando: Callable[[Entrada, Contexto], bool]
    selo: str
    texto: str
    essencial: bool = False
    so_se: Callable[[Contexto], bool] | None = None


@dataclass(frozen=True)
class Nota:
    n: int
    razoes: tuple[Razao, ...]
    peso: str


@dataclass(frozen=True)
class Motivo:
    """Por que este aparelho vai para esta entrada, e quanto isso vale."""

    razoes: tuple[Razao, ...]
    peso: str
    ganho: float
    forcado: bool
    essencial: bool


@dataclass(frozen=True)
class Plano:
    """entrada -> aparelho, e o motivo de cada um."""

    plano: Mapping[str, str]
    motivo: Mapping[str, Motivo]


@dataclass(frozen=True)
class Linha:
    selo: str
    texto: str


@dataclass(frozen=True)
class Movimento:
    """Uma ordem de serviço: o que fazer, e de onde eu sei."""

    titulo: str
    linhas: tuple[Linha, ...]
    essencial: bool = False
    ganho: float = 0.0
    sem_numero: bool = False


@dataclass(frozen=True)
class Veredito:
    """O julgamento de uma entrada para o aparelho que está na mão."""

    v: str
    texto: str
    porque: str


@dataclass(frozen=True)
class Mudanca:
    """Um aparelho que mudou de caminho entre duas leituras."""

    aparelho: Aparelho
    antes: str | None
    agora: str | None
    entrada_antes: str | None
    entrada_agora: str | None


@dataclass(frozen=True)
class SemEntrada:
    """Um aparelho que a leitura vê e o mapa não sabe onde está."""

    aparelho: Aparelho
    caminho: str
    regiao: str | None


@dataclass(frozen=True)
class Adaptador:
    id: str
    entrada: str | None
    rotulo: str


@dataclass(frozen=True)
class Controle:
    """Um controle e o adaptador em que ele JÁ está — o bond nasce preso."""

    nome: str
    mic: bool
    onde: str


@dataclass(frozen=True)
class PlanoDosControles:
    adaptadores: tuple[Adaptador, ...]
    carga: Mapping[str, float]
    destino: Mapping[str, str]
    cabe: bool
    sobra: int


@dataclass(frozen=True)
class Variante:
    id: str
    rotulo: str
    descricao: str
    opcoes: Opcoes = field(default_factory=Opcoes)


_SO_DIGITOS = re.compile(r"^(0|[1-9][0-9]*)$")
_CAMINHO = re.compile(r"^(\d+)-(.+)$")


def _chaves_em_ordem_js(d: Mapping[str, object]) -> list[str]:
    """As chaves na ordem em que o JavaScript as percorre."""
    inteiras = sorted((k for k in d if _SO_DIGITOS.match(k)), key=int)
    vistas = set(inteiras)
    return inteiras + [k for k in d if k not in vistas]


def todas_as_entradas(faces: Iterable[Face]) -> list[Entrada]:
    """Todas as entradas de todas as faces, incluindo as da ponta do extensor."""
    fora: list[Entrada] = []
    for face in faces:
        for entrada in face.entradas:
            fora.append(entrada)
            if entrada.filho is not None:
                fora.append(entrada.filho)
    return fora


def por_num(faces: Iterable[Face], n: str | None) -> Entrada | None:
    """A entrada de número ``n``, ou ``None`` se não existe em face nenhuma."""
    if n is None:
        return None
    for entrada in todas_as_entradas(faces):
        if entrada.n == str(n):
            return entrada
    return None


def _mae_de(faces: Iterable[Face], n: str) -> Entrada | None:
    for entrada in todas_as_entradas(faces):
        if entrada.filho is not None and entrada.filho.n == str(n):
            return entrada
    return None


def _face_da_entrada(faces: Iterable[Face], n: str) -> Face | None:
    for face in faces:
        for entrada in face.entradas:
            if entrada.n == n or (entrada.filho is not None and entrada.filho.n == n):
                return face
    return None


def _acha(mesa: Mesa, ident: str | None) -> Aparelho | None:
    if ident is None:
        return None
    for aparelho in mesa.aparelhos:
        if aparelho.id == ident:
            return aparelho
    return None


def _classe_de(mesa: Mesa, ident: str | None) -> str | None:
    aparelho = _acha(mesa, ident)
    return aparelho.classe if aparelho else None


def eh_radio(classe: str | None) -> bool:
    """Emite em 2,4 GHz e, portanto, atrapalha e é atrapalhado por vizinho."""
    return classe in CLASSES_DE_RADIO


def entrada_de_em(plano: Mapping[str, str], ident: str) -> str | None:
    """A entrada que este aparelho ocupa dentro de um plano (ou da alocação)."""
    for entrada, quem in plano.items():
        if quem == ident:
            return entrada
    return None


def ocupada(faces: Iterable[Face], plano: Mapping[str, str], entrada: Entrada) -> bool:
    """Um dongle na entrada-filha ocupa também a entrada-mãe: o extensor fica ali."""
    if entrada.n in plano:
        return True
    if entrada.filho is not None and entrada.filho.n in plano:
        return True
    mae = _mae_de(faces, entrada.n)
    return bool(mae is not None and mae.n in plano)


def alocacao(mapa: Mapa, leitura: Leitura) -> dict[str, str]:
    """entrada -> id do aparelho. **Derivado**, nunca guardado."""
    fora: dict[str, str] = {}
    for entrada in _chaves_em_ordem_js(mapa):
        caminho = mapa[entrada]
        for ident, medido in leitura.items():
            if medido == caminho:
                fora[entrada] = ident
                break
    return fora


def caminho_do_hub(mesa: Mesa) -> str | None:
    """O caminho do hub externo AGORA — ``None`` quando ele não está na mesa."""
    for aparelho in mesa.aparelhos:
        if aparelho.classe == "hub":
            return mesa.leitura.get(aparelho.id)
    return None


def regiao_do_caminho(caminho: str | None, caminho_hub: str | None) -> str | None:
    """``"hub"``, ``"pc"`` ou ``None`` — deduzido do barramento, não chutado."""
    if not caminho_hub or not caminho:
        return None
    if caminho.startswith(caminho_hub + "."):
        return "hub"
    mh = _CAMINHO.match(caminho_hub)
    mc = _CAMINHO.match(caminho)
    if mh and mc and mc.group(1) != mh.group(1) and mc.group(2).startswith(mh.group(2) + "."):
        return "hub"
    return "pc"


def sem_entrada(mesa: Mesa) -> list[SemEntrada]:
    """Os aparelhos que a leitura vê e o mapa não sabe onde estão."""
    conhecidos = {mesa.mapa[k] for k in _chaves_em_ordem_js(mesa.mapa)}
    hub = caminho_do_hub(mesa)
    fora: list[SemEntrada] = []
    for aparelho in mesa.aparelhos:
        caminho = mesa.leitura.get(aparelho.id)
        if not caminho or caminho in conhecidos:
            continue
        fora.append(SemEntrada(aparelho, caminho, regiao_do_caminho(caminho, hub)))
    return fora


def candidatas(mesa: Mesa, regiao: str) -> list[Entrada]:
    """As entradas daquela região que ainda não foram declaradas."""
    declaradas = set(mesa.mapa)
    alvo = "hub" if regiao == "hub" else "pc"
    return [e for e in todas_as_entradas(mesa.faces) if e.n not in declaradas and e.onde == alvo]


REGRAS: Mapping[str, tuple[Regra, ...]] = {
    "teclado": (
        Regra(100, lambda p, c: p.onde == "pc", SELO_ESPEC, essencial=True,
              texto="entrada direta do PC: hub externo nem sempre é ligado pelo firmware,"
                    " e sem teclado você não entra na BIOS"),
        Regra(20, lambda p, c: c.perto, SELO_DERIVADO,
              texto="na frente, que é a mais perto de você"),
        Regra(-30, lambda p, c: c.vizinho_radio, SELO_ESPEC, essencial=True,
              texto="longe de outro rádio de 2,4 GHz — dois receptores encostados se atrapalham"),
        Regra(-6, lambda p, c: p.usb == 3, SELO_DERIVADO,
              texto="sem gastar uma entrada azul, que ele não usa"),
    ),
    "wifi": (
        Regra(100, lambda p, c: p.onde == "pc" and c.wifi_superspeed, SELO_ESPEC,
              essencial=True,
              texto="fora do hub: o tráfego dele em 5 Gbps é o que vira ruído em 2,4 GHz"
                    " para os dongles do mesmo hub"),
        Regra(40, lambda p, c: p.usb == 3, SELO_DERIVADO,
              texto="entrada azul, para ele manter a velocidade"),
        Regra(-30, lambda p, c: c.vizinho_radio, SELO_ESPEC, essencial=True,
              texto="sem outro rádio colado"),
    ),
    "bt": (
        Regra(60, lambda p, c: c.altura == "acima", SELO_DERIVADO,
              texto=FRASE_DA_ALTURA["acima"]),
        Regra(25, lambda p, c: p.esticada, SELO_DERIVADO,
              texto="na ponta do extensor: a antena que fica mais longe das outras"),
        Regra(-120, lambda p, c: p.onde == "hub" and c.superspeed_no_hub, SELO_ESPEC,
              essencial=True, so_se=lambda c: c.wifi_superspeed,
              texto="sem o Wi-Fi usando o SuperSpeed do mesmo hub"),
        Regra(-45, lambda p, c: c.vizinho_radio, SELO_ESPEC, essencial=True,
              texto="sem outro rádio de 2,4 GHz na entrada colada"),
    ),
    "mouse": (
        Regra(40, lambda p, c: p.onde == "pc", SELO_DERIVADO,
              texto="entrada direta do PC"),
        Regra(-40, lambda p, c: c.vizinho_radio, SELO_ESPEC, essencial=True,
              texto="longe do receptor do teclado — dois rádios de 2,4 GHz encostados"
                    " se atrapalham"),
        Regra(10, lambda p, c: p.usb == 2, SELO_DERIVADO,
              texto="entrada preta, sem gastar a azul que ele não usa"),
    ),
    "webcam": (
        Regra(12, lambda p, c: p.usb == 2, SELO_DERIVADO,
              texto="entrada preta: a webcam não usa a velocidade da azul,"
                    " e a azul faz falta a quem usa"),
        Regra(6, lambda p, c: p.onde == "pc", SELO_DERIVADO,
              texto="direta do PC, sem gastar entrada do hub"),
    ),
    "hub": (
        Regra(40, lambda p, c: p.onde == "pc", SELO_DERIVADO, essencial=True,
              texto="entrada direta do PC — o hub não pode pendurar em si mesmo"),
        Regra(20, lambda p, c: p.usb == 3, SELO_DERIVADO,
              texto="entrada azul, para o hub entregar o que ele oferece"),
    ),
}


def _bonus_separacao(entrada: Entrada, ja_postos: Sequence[Entrada]) -> tuple[int, Razao | None]:
    """Quanto mais longe do irmão mais próximo, melhor: +6 por posição, teto 6."""
    if not ja_postos or entrada.pos is None:
        return 0, None
    d = min(abs((q.pos or 0) - entrada.pos) for q in ja_postos)
    plural = "ão" if d == 1 else "ões"
    return min(d, 6) * 6, Razao(
        SELO_ESPEC,
        f"com {d} posiç{plural} de folga até o dongle mais próximo"
        " — dois rádios colados se atrapalham",
    )


def _usb_do_wifi(mesa: Mesa) -> int | None:
    """A velocidade que o adaptador Wi-Fi alcança (``None``: não se sabe, ou não há adaptador)."""
    for aparelho in mesa.aparelhos:
        if aparelho.classe == "wifi":
            return aparelho.usb
    return None


def _wifi_superspeed(mesa: Mesa) -> bool:
    """O adaptador Wi-Fi não é USB 2 sabido e o hub tem entrada USB 3: o tráfego dele pode ser
    SuperSpeed."""
    return _usb_do_wifi(mesa) != 2 and any(
        e.onde == "hub" and e.usb == 3 for e in todas_as_entradas(mesa.faces)
    )


def _superspeed_no_hub(mesa: Mesa, plano: Mapping[str, str], aloc: Mapping[str, str]) -> bool:
    """O Wi-Fi que não é USB 2 sabido está (ou vai ficar) numa entrada USB 3 do hub?"""
    for aparelho in mesa.aparelhos:
        if aparelho.classe != "wifi":
            continue
        onde = entrada_de_em(plano, aparelho.id) or entrada_de_em(aloc, aparelho.id)
        entrada = por_num(mesa.faces, onde)
        return bool(
            entrada is not None and entrada.onde == "hub" and entrada.usb == 3
            and aparelho.usb != 2
        )
    return False


def nota_de(
    mesa: Mesa,
    aparelho: Aparelho,
    entrada: Entrada,
    plano: Mapping[str, str],
    ja_postos: Sequence[Entrada],
    aloc: Mapping[str, str],
) -> Nota:
    """A nota deste aparelho nesta entrada, com os porquês que a explicam."""
    face = _face_da_entrada(mesa.faces, entrada.n)
    vizinho: str | None = None
    if entrada.par:
        vizinho = _classe_de(mesa, plano.get(entrada.par) or aloc.get(entrada.par))
    ctx = Contexto(
        perto=bool(face is not None and face.perto),
        vizinho_radio=eh_radio(vizinho),
        superspeed_no_hub=_superspeed_no_hub(mesa, plano, aloc),
        altura=mesa.altura,
        wifi_superspeed=_wifi_superspeed(mesa),
    )

    regras = REGRAS.get(aparelho.classe, ())
    n = 0
    razoes: list[Razao] = []
    peso = "melhora"
    for regra in regras:
        if not regra.quando(entrada, ctx):
            continue
        n += regra.n
        if regra.n > 0:
            razoes.append(Razao(regra.selo, regra.texto))
            if regra.essencial:
                peso = "essencial"
    for regra in regras:
        if regra.n >= 0 or regra.quando(entrada, ctx):
            continue
        if regra.so_se is not None and not regra.so_se(ctx):
            continue
        razoes.append(Razao(regra.selo, regra.texto))
        if regra.essencial:
            peso = "essencial"

    if aparelho.classe == "bt":
        bonus, razao = _bonus_separacao(entrada, ja_postos)
        n += bonus
        if bonus > 0 and razao is not None:
            razoes.append(razao)

    return Nota(n=n, razoes=tuple(razoes), peso=peso)


def _sem_proibicao(_entrada: Entrada) -> bool:
    return False


def _receita_manda_mover(de: str | None, para: str | None, motivo: Motivo | None) -> bool:
    """A ÚNICA regra de *"isto vira ordem de serviço"* — e tem um dono só."""
    if not para or de == para:
        return False
    return not de or (motivo is not None and motivo.ganho > 0)


def planejar(mesa: Mesa, op: Opcoes | None = None) -> Plano:
    """O melhor arranjo, e por quê — entrada por entrada."""
    op = op or Opcoes()
    proibida = op.proibir or _sem_proibicao
    aloc = alocacao(mesa.mapa, mesa.leitura)

    plano: dict[str, str] = {}
    motivo: dict[str, Motivo] = {}
    entradas = [e for e in todas_as_entradas(mesa.faces) if not proibida(e)]
    ja_postos: list[Entrada] = []
    _o_que_o_plano_nao_sabe_arrumar_fica(mesa, plano, motivo, aloc)

    for classe in ORDEM_DE_DECISAO:
        for aparelho in [a for a in mesa.aparelhos if a.classe == classe]:
            livres = [e for e in entradas if not ocupada(mesa.faces, plano, e)]
            if not livres:
                continue
            atual = entrada_de_em(aloc, aparelho.id)

            melhor: Entrada | None = None
            melhor_nota: Nota | None = None
            melhor_efetiva = 0
            for candidata in livres:
                nota = nota_de(mesa, aparelho, candidata, plano, ja_postos, aloc)
                efetiva = nota.n + (op.bonus_parado if candidata.n == atual else 0)
                if melhor is None or efetiva > melhor_efetiva:
                    melhor, melhor_nota, melhor_efetiva = candidata, nota, efetiva
            if melhor is None or melhor_nota is None:
                continue

            plano[melhor.n] = aparelho.id
            motivo[aparelho.id] = _motivo_de(
                mesa, aparelho, atual, plano, ja_postos, aloc, melhor_nota
            )
            if aparelho.classe == "bt":
                ja_postos.append(melhor)

    _intercambiaveis_ficam(mesa, plano, motivo, ja_postos, aloc)
    _o_mapa_so_move_o_que_a_receita_manda(mesa, plano, motivo, ja_postos, aloc, proibida)
    return Plano(plano=plano, motivo=motivo)


def _o_que_o_plano_nao_sabe_arrumar_fica(
    mesa: Mesa,
    plano: dict[str, str],
    motivo: dict[str, Motivo],
    aloc: Mapping[str, str],
) -> None:
    """O aparelho de classe fora de ``ORDEM_DE_DECISAO`` fica onde está, e a entrada fica com ele.

    AS-DICAS-SAO-CARTOES-COM-UM-GESTO-01 (04/10/2026, pré-condição do botão de cada cartão): um
    pendrive, uma placa de captura ou um Wi-Fi que a máquina não classificou nunca entra no
    plano; sem esta reserva a entrada dele valia como livre, outro aparelho a recebia e o mapa
    dizia «sai daqui» sem destino. Fica no plano com o motivo «fica» (``ganho`` zero).
    """
    for aparelho in mesa.aparelhos:
        if aparelho.classe in ORDEM_DE_DECISAO:
            continue
        atual = entrada_de_em(aloc, aparelho.id)
        if not atual or atual in plano:
            continue
        plano[atual] = aparelho.id
        motivo[aparelho.id] = Motivo(
            razoes=(), peso="melhora", ganho=0.0, forcado=False, essencial=False)


def _porque_a_variante_tirou(entrada: str) -> str:
    return f"esta opção não usa {com_artigo(entrada)}, onde ele está hoje"


def _o_mapa_so_move_o_que_a_receita_manda(
    mesa: Mesa,
    plano: dict[str, str],
    motivo: dict[str, Motivo],
    ja_postos: Sequence[Entrada],
    aloc: Mapping[str, str],
    proibida: Callable[[Entrada], bool],
) -> None:
    """``D-MAPA-SEM-RECEITA`` (25/08/2026): se não há ordem, o mapa não move nada."""
    for aparelho in mesa.aparelhos:
        de = entrada_de_em(aloc, aparelho.id)
        para = entrada_de_em(plano, aparelho.id)
        if not de or not para or de == para:
            continue
        if _receita_manda_mover(de, para, motivo.get(aparelho.id)):
            continue

        entrada_de_hoje = por_num(mesa.faces, de)
        if entrada_de_hoje is None:
            continue

        del plano[para]
        tirada = proibida(entrada_de_hoje)
        volta = not tirada and not ocupada(mesa.faces, plano, entrada_de_hoje)
        destino = de if volta else para
        entrada = entrada_de_hoje if volta else por_num(mesa.faces, para)
        plano[destino] = aparelho.id
        if entrada is None:
            continue
        vizinhos = [q for q in ja_postos if q.n != destino]
        nota = nota_de(mesa, aparelho, entrada, plano, vizinhos, aloc)
        novo = _motivo_de(mesa, aparelho, de, plano, (), aloc, nota)
        if not volta and not novo.forcado:
            novo = Motivo(
                razoes=(Razao(SELO_DERIVADO, _porque_a_variante_tirou(mesa.na_frase(de))),
                        *novo.razoes),
                peso=novo.peso, ganho=math.inf, forcado=True, essencial=True,
            )
        motivo[aparelho.id] = novo


def _motivo_de(
    mesa: Mesa,
    aparelho: Aparelho,
    atual: str | None,
    plano: Mapping[str, str],
    ja_postos: Sequence[Entrada],
    aloc: Mapping[str, str],
    nota: Nota,
) -> Motivo:
    """Quanto este destino melhora — e se o movimento foi forçado por terceiro."""
    tomada = bool(atual and plano.get(atual) and plano.get(atual) != aparelho.id)
    entrada_atual = por_num(mesa.faces, atual) if (atual and not tomada) else None
    nota_atual = (
        nota_de(mesa, aparelho, entrada_atual, plano, ja_postos, aloc).n
        if entrada_atual is not None
        else -math.inf
    )
    razoes = list(nota.razoes)
    if tomada and atual is not None:
        outro = _acha(mesa, plano.get(atual))
        razoes.insert(0, Razao(
            SELO_DERIVADO,
            f"{com_artigo(mesa.na_frase(atual))} passou a ser do {outro.tipo if outro else ''},"
            " então este precisa de outro lugar",
        ))
    ganho = math.inf if tomada else (nota.n - nota_atual)
    return Motivo(
        razoes=tuple(razoes),
        peso=nota.peso,
        ganho=ganho,
        forcado=tomada,
        essencial=tomada or (nota.peso == "essencial" and (nota.n - nota_atual) >= 30),
    )


def _intercambiaveis_ficam(
    mesa: Mesa,
    plano: dict[str, str],
    motivo: dict[str, Motivo],
    ja_postos: Sequence[Entrada],
    aloc: Mapping[str, str],
) -> None:
    """A segunda regra que salva a credibilidade: irmão não troca com irmão."""
    por_modelo: dict[str, list[Aparelho]] = {}
    for aparelho in mesa.aparelhos:
        por_modelo.setdefault(f"{aparelho.classe}|{aparelho.nome}", []).append(aparelho)

    for grupo in por_modelo.values():
        if len(grupo) < 2:
            continue
        destinos = [d for d in (entrada_de_em(plano, a.id) for a in grupo) if d]
        if len(destinos) < 2:
            continue

        novo: dict[str, str] = {}
        sobram = list(destinos)
        pendentes: list[Aparelho] = []
        for aparelho in grupo:
            hoje = entrada_de_em(aloc, aparelho.id)
            if hoje and hoje in sobram:
                novo[aparelho.id] = hoje
                sobram.remove(hoje)
            else:
                pendentes.append(aparelho)
        for aparelho in pendentes:
            if sobram:
                novo[aparelho.id] = sobram.pop(0)

        for destino in destinos:
            plano.pop(destino, None)
        for aparelho in grupo:
            if aparelho.id in novo:
                plano[novo[aparelho.id]] = aparelho.id

        for aparelho in grupo:
            onde = novo.get(aparelho.id)
            if not onde:
                continue
            entrada = por_num(mesa.faces, onde)
            if entrada is None:
                continue
            vizinhos = [q for q in ja_postos if q.n != onde]
            nota = nota_de(mesa, aparelho, entrada, plano, vizinhos, aloc)
            motivo[aparelho.id] = _motivo_de(
                mesa, aparelho, entrada_de_em(aloc, aparelho.id), plano, (), aloc, nota
            )


def _em_atributo(texto: str) -> str:
    """O texto como o ``emAtributo`` da página o escapa (o título vai direto ao ``innerHTML``)."""
    return (texto.replace("&", "&amp;").replace('"', "&quot;").replace("'", "&#39;")
            .replace("<", "&lt;").replace(">", "&gt;"))


_FECHO = Movimento(
    titulo="O que muda quando você terminar",
    sem_numero=True,
    linhas=(
        Linha(SELO_DERIVADO,
              "Os dongles ficam no alto e separados, com o Wi-Fi fora do hub deles."),
        Linha(SELO_DERIVADO,
              "<b>Quanto isso melhora o seu Bluetooth não foi medido nesta máquina.</b>"
              " O ensaio que responde conta os quadros que chegam e confere se vieram"
              " inteiros — antes e depois da mudança."),
    ),
)


def receita(mesa: Mesa, op: Opcoes | None = None) -> list[Movimento]:
    """Só entra aqui o que MELHORA."""
    resultado = planejar(mesa, op)
    aloc = alocacao(mesa.mapa, mesa.leitura)
    movimentos: list[Movimento] = []

    for aparelho in mesa.aparelhos:
        de = entrada_de_em(aloc, aparelho.id)
        para = entrada_de_em(resultado.plano, aparelho.id)
        motivo = resultado.motivo.get(
            aparelho.id, Motivo((), "melhora", 0.0, forcado=False, essencial=False)
        )
        if not _receita_manda_mover(de, para, motivo):
            continue

        linhas = [_linha_de_hoje(mesa, aparelho, de)]
        for razao in motivo.razoes[:3]:
            linhas.append(Linha(razao.selo, razao.texto[:1].upper() + razao.texto[1:] + "."))

        nome_dado = mesa.nomes.get(para) if para else None
        titulo = (f"{_em_atributo(aparelho.tipo)} → "
                  f"{_em_atributo(rotulo(para, nome_dado))}")
        movimentos.append(Movimento(
            titulo=titulo, linhas=tuple(linhas),
            essencial=motivo.essencial, ganho=motivo.ganho,
        ))

    movimentos.sort(key=lambda m: (0 if m.essencial else 1, -m.ganho))
    if movimentos:
        movimentos.append(_FECHO)
    return movimentos


def _linha_de_hoje(mesa: Mesa, aparelho: Aparelho, de: str | None) -> Linha:
    if not de:
        return Linha(SELO_MEDIDO, "Ele apareceu no sistema e ainda não tem lugar no mapa.")
    caminho = mesa.leitura.get(aparelho.id) or ""
    entrada = por_num(mesa.faces, de)
    no_hub = entrada is not None and entrada.onde == "hub"
    if (
        no_hub and entrada is not None and aparelho.classe == "wifi"
        and aparelho.usb != 2 and entrada.usb == 3
    ):
        if not caminho:
            return Linha(SELO_DERIVADO,
                         "Hoje ele está no hub, e é o <b>tráfego</b> dele que irradia.")
        return Linha(SELO_MEDIDO,
                     f"Hoje ele está no hub (<code>{caminho}</code>),"
                     " e é o <b>tráfego</b> dele que irradia.")
    if no_hub and aparelho.classe == "teclado":
        return Linha(SELO_MEDIDO, f"Hoje ele está pendurado no hub (<code>{caminho}</code>).")
    onde = com_artigo(f"<b>{mesa.na_frase(de)}</b>", em=True)
    return Linha(SELO_MEDIDO, f"Hoje ele está {onde} (<code>{caminho}</code>).")


def frase_da_colada(tipo: str, entrada: str) -> str:
    """O porquê do «vale evitar»: «colada no Mouse, na Entrada 7» (``entrada`` já pelo dono)."""
    return f"colada no {tipo}, {com_artigo(entrada, em=True)}"


def julgar(
    entrada: Entrada,
    na_mao: str | None,
    mesa: Mesa,
    segurando: str | None = None,
) -> Veredito | None:
    """O que dizer desta entrada para o aparelho que está na mão do usuário."""
    aloc = alocacao(mesa.mapa, mesa.leitura)

    quem = aloc.get(entrada.n)
    if quem:
        aparelho = _acha(mesa, quem)
        tipo = aparelho.tipo if aparelho else ""
        return Veredito("cheia", "Ocupada", f"{tipo} — clique para tirar")
    if ocupada(mesa.faces, aloc, entrada):
        return Veredito("cheia", "Ocupada",
                        "Com o extensor" if entrada.filho else "A entrada-mãe está em uso")

    if segurando:
        regiao = regiao_do_caminho(mesa.leitura.get(segurando), caminho_do_hub(mesa))
        mesma = regiao is None or (
            entrada.onde == "hub" if regiao == "hub" else entrada.onde == "pc"
        )
        if not mesma:
            return Veredito("fora", "Outra região",
                            "este está no hub" if regiao == "hub" else "este está direto no PC")

    if not na_mao:
        return None

    no_hub = entrada.onde == "hub"
    vizinho = _acha(mesa, aloc.get(entrada.par)) if entrada.par else None
    vz_radio = vizinho is not None and eh_radio(vizinho.classe)
    colada = (
        frase_da_colada(vizinho.tipo, mesa.na_frase(entrada.par))
        if vizinho and entrada.par else ""
    )
    superspeed = _superspeed_no_hub(mesa, {}, aloc)

    if na_mao == "bt":
        if no_hub and superspeed:
            return Veredito("ruim", "Evite", "o Wi-Fi usa o SuperSpeed deste mesmo hub,"
                                             " e esse tráfego vira ruído em 2,4 GHz")
        if vz_radio:
            return Veredito("evite", "Vale evitar", colada)
        if entrada.esticada:
            return Veredito("melhor", "Melhor lugar",
                            "na ponta do extensor: a antena mais longe das outras")
        return _veredito_da_altura(mesa.altura)

    if na_mao == "wifi":
        if no_hub and _usb_do_wifi(mesa) != 2 and entrada.usb == 3:
            return Veredito("ruim", "Evite",
                            "aqui o tráfego dele em 5 Gbps fica ao lado dos dongles do controle")
        if no_hub and _usb_do_wifi(mesa) == 2:
            if vz_radio:
                return Veredito("evite", "Vale evitar", colada)
            if entrada.usb == 3:
                return Veredito("serve", "Serve", "gasta uma entrada azul que ele não usa")
            return Veredito("melhor", "Melhor lugar", "entrada preta, longe de outro rádio")
        if entrada.usb != 3:
            return Veredito("evite", "Vale evitar", "entrada preta — o Wi-Fi perde velocidade")
        if vz_radio:
            return Veredito("evite", "Vale evitar", colada)
        return Veredito("melhor", "Melhor lugar",
                        "azul, direta do PC e longe das antenas de rádio")

    if na_mao == "teclado":
        if no_hub:
            return Veredito("ruim", "Evite", "no hub você pode ficar sem teclado na BIOS")
        if vz_radio:
            return Veredito("evite", "Vale evitar", colada)
        return Veredito("melhor", "Melhor lugar",
                        "direta do PC — funciona na BIOS e na recuperação")

    if na_mao == "mouse":
        if vz_radio:
            return Veredito("evite", "Vale evitar", colada)
        if no_hub and superspeed:
            return Veredito("evite", "Vale evitar", "hub com o tráfego do Wi-Fi ao lado")
        if entrada.usb == 3:
            return Veredito("serve", "Serve", "gasta uma entrada azul que ele não usa")
        return Veredito("melhor", "Melhor lugar", "entrada preta, longe de outro rádio")

    if na_mao == "webcam":
        if entrada.usb == 3:
            return Veredito("serve", "Serve", "gasta uma entrada azul que a webcam não precisa")
        return Veredito("melhor", "Melhor lugar", "entrada preta, que é o que a webcam pede")

    return None


def julgar_o_controle_no_cabo(*, em_hub: bool, quedas: int | None) -> Veredito:
    """O que dizer de uma entrada onde o controle da Sony foi medido: serve ou vale evitar.

    Só o que a medida da própria entrada diz: o hub no caminho ou as quedas dos últimos sete
    dias. Quedas desconhecidas (``None``) não condenam a entrada.
    """
    if em_hub:
        return Veredito(
            "evite", "Vale evitar", "num hub: o controle pode cair quando o hub divide a energia"
        )
    if quedas:
        vezes = "uma queda" if quedas == 1 else f"{quedas} quedas"
        return Veredito("evite", "Vale evitar", f"{vezes} em 7 dias nesta entrada")
    return Veredito("serve", "Serve", "direta no computador, sem quedas: boa para o controle")


def _veredito_da_altura(altura: str | None) -> Veredito:
    """O dongle sem outro motivo serve, com a altura que a pessoa respondeu ou a entrada direta."""
    return Veredito("serve", "Serve", FRASE_DA_ALTURA.get(altura or "", FRASE_SEM_ALTURA))


VARIANTES: tuple[Variante, ...] = (
    Variante("melhor", "O melhor no papel",
             "Sem restrição: o arranjo que a regra escolhe quando tudo é possível.",
             Opcoes()),
    Variante("poucos", "Mexendo o mínimo",
             "Aceita um lugar pior para você mexer em menos coisas."
             " Bom quando desmontar a mesa custa caro.",
             Opcoes(bonus_parado=45)),
    Variante("sem-ext", "Sem o extensor",
             "Para quando o cabo de extensão não alcança onde você queria,"
             " ou você não quer usá-lo.",
             Opcoes(proibir=lambda p: p.esticada)),
    Variante("so-pc", "Sem usar o hub",
             "Só as entradas do gabinete. É o caso de quem não tem hub — e de notebook.",
             Opcoes(proibir=lambda p: p.onde == "hub")),
)


def variante_por_id(ident: str) -> Variante:
    for variante in VARIANTES:
        if variante.id == ident:
            return variante
    return VARIANTES[0]


def consequencias(mesa: Mesa, op: Opcoes | None = None) -> list[str]:
    """O que se perde nesta variante, **em palavra**."""
    plano = planejar(mesa, op).plano
    fora: list[str] = []

    bts = [
        e for e in (
            por_num(mesa.faces, entrada_de_em(plano, a.id))
            for a in mesa.aparelhos if a.classe == "bt"
        ) if e is not None
    ]
    if bts and mesa.altura == "abaixo":
        fora.append("os dongles ficam abaixo da cabeça")
    if not any(e.esticada for e in bts):
        fora.append("o extensor não é usado")

    poss = sorted(e.pos for e in bts if e.pos is not None)
    if len(poss) > 1 and min(poss[i + 1] - poss[i] for i in range(len(poss) - 1)) <= 1:
        fora.append("dois dongles ficam em entradas coladas")

    colados = 0
    for aparelho in mesa.aparelhos:
        if not eh_radio(aparelho.classe):
            continue
        entrada = por_num(mesa.faces, entrada_de_em(plano, aparelho.id))
        if entrada is None or not entrada.par:
            continue
        if eh_radio(_classe_de(mesa, plano.get(entrada.par))):
            colados += 1
    if colados:
        fora.append(f"{-(-colados // 2)} par(es) de rádio ficam colados")
    return fora


def qualidade(mesa: Mesa, op: Opcoes | None = None) -> int:
    """A nota total de um plano. **Só** para ordenar variantes entre si."""
    resultado = planejar(mesa, op)
    aloc = alocacao(mesa.mapa, mesa.leitura)
    total = 0
    ja_postos: list[Entrada] = []
    for aparelho in mesa.aparelhos:
        onde = entrada_de_em(resultado.plano, aparelho.id)
        if not onde:
            total -= 60
            continue
        entrada = por_num(mesa.faces, onde)
        if entrada is None:
            continue
        total += nota_de(mesa, aparelho, entrada, resultado.plano, ja_postos, aloc).n
        if aparelho.classe == "bt":
            ja_postos.append(entrada)
    return total


def reexame(mesa: Mesa, antes: Leitura, agora: Leitura) -> list[Mudanca]:
    """Quem mudou de lugar entre duas leituras — e para onde, quando dá para saber."""
    por_caminho: dict[str, str] = {}
    for entrada in _chaves_em_ordem_js(mesa.mapa):
        por_caminho[mesa.mapa[entrada]] = entrada

    mudou: list[Mudanca] = []
    for aparelho in mesa.aparelhos:
        de = antes.get(aparelho.id)
        para = agora.get(aparelho.id)
        if de == para:
            continue
        mudou.append(Mudanca(
            aparelho=aparelho, antes=de, agora=para,
            entrada_antes=por_caminho.get(de) if de else None,
            entrada_agora=por_caminho.get(para) if para else None,
        ))
    return mudou


CUSTO_SEM_MIC = HZ_INPUT_SEM_MIC * SLOTS_POR_RELATORIO
CUSTO_COM_MIC = (HZ_INPUT_COM_MIC + HZ_AUDIO_COM_MIC) * SLOTS_POR_RELATORIO
SLOTS = SLOTS_POR_SEGUNDO


def adaptadores_da_mesa(mesa: Mesa) -> tuple[Adaptador, ...]:
    """Os adaptadores Bluetooth e a entrada de cada um, quando é sabida."""
    aloc = alocacao(mesa.mapa, mesa.leitura)
    fora: list[Adaptador] = []
    for aparelho in mesa.aparelhos:
        if aparelho.classe != "bt":
            continue
        entrada = entrada_de_em(aloc, aparelho.id)
        fora.append(Adaptador(
            id=aparelho.id, entrada=entrada,
            rotulo=mesa.na_frase(entrada) if entrada else "entrada por confirmar",
        ))
    return tuple(fora)


def _custo(controle: Controle) -> float:
    return CUSTO_COM_MIC if controle.mic else CUSTO_SEM_MIC


def plano_dos_controles(
    controles: Sequence[Controle],
    adaptadores: Sequence[Adaptador],
) -> PlanoDosControles:
    """Em qual adaptador cada controle deve ficar."""
    if not adaptadores:
        return PlanoDosControles((), {}, {}, cabe=False, sobra=0)

    carga: dict[str, float] = {a.id: 0.0 for a in adaptadores}
    destino: dict[str, str] = {}

    orfaos: list[Controle] = []
    for controle in controles:
        if controle.onde in carga:
            destino[controle.nome] = controle.onde
            carga[controle.onde] += _custo(controle)
        else:
            orfaos.append(controle)

    for controle in orfaos:
        alvo = _menos_carregado(adaptadores, carga)
        destino[controle.nome] = alvo
        carga[alvo] += _custo(controle)

    for _ in range(len(controles) * 2):
        cheio = _mais_carregado(adaptadores, carga)
        vazio = _menos_carregado(adaptadores, carga)
        if cheio == vazio:
            break
        candidatos = [c for c in controles if destino.get(c.nome) == cheio]
        if not candidatos:
            break
        controle = candidatos[-1]
        pico_antes = carga[cheio]
        pico_depois = max(carga[cheio] - _custo(controle), carga[vazio] + _custo(controle))
        if pico_depois >= pico_antes:
            break
        carga[cheio] -= _custo(controle)
        carga[vazio] += _custo(controle)
        destino[controle.nome] = vazio

    pico = max(carga[a.id] for a in adaptadores)

    teste = dict(carga)
    sobra = 0
    while sobra < 32:
        alvo = _menos_carregado(adaptadores, teste)
        if teste[alvo] + CUSTO_COM_MIC > SLOTS:
            break
        teste[alvo] += CUSTO_COM_MIC
        sobra += 1

    return PlanoDosControles(
        adaptadores=tuple(adaptadores), carga=carga, destino=destino,
        cabe=pico <= SLOTS, sobra=sobra,
    )


def _menos_carregado(adaptadores: Sequence[Adaptador], carga: Mapping[str, float]) -> str:
    alvo = adaptadores[0].id
    for adaptador in adaptadores:
        if carga[adaptador.id] < carga[alvo]:
            alvo = adaptador.id
    return alvo


def _mais_carregado(adaptadores: Sequence[Adaptador], carga: Mapping[str, float]) -> str:
    alvo = adaptadores[0].id
    for adaptador in adaptadores:
        if carga[adaptador.id] > carga[alvo]:
            alvo = adaptador.id
    return alvo
