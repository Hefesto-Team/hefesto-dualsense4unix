"""entrada_a_entrada.py — o motor do «Mapear Entrada a Entrada».

ENTRADA-A-ENTRADA-01 (23/09/2026), a R9 das doze decisões de produto do rádio:
*ligar de verdade*. A palavra de produto é a especificação:

    "A ideia é usarmos um dualsense e o USB pra sairmos de porta em porta
     mapeando conectando e removendo e falando qual entrada é qual ali. (…) E
     isso tem que ser interligado com o resto das features nossas."
                                                  — citação literal

A cerimônia da aba 08 era eco: três telas por âncora, zero gesto, zero campo.
Este módulo é o motor por trás das telas. A fiação na página é da
TRANSPLANTE-DA-SECAO-01.

O MOTOR SERVE AS TRÊS TELAS APROVADAS (ENTRADA-A-ENTRADA-02)
-------------------------------------------------------------

A conferência da 01 achou que as três telas da âncora
``#mapear-entrada-a-entrada`` descrevem o fluxo da ``LogicaDaCalibracao``
(``interface/calibracao_das_entradas``), e o motor da 01 perguntava a face a cada
plug. Decisão registrada: **o motor serve as telas aprovadas** — a regra
da casa, implemente a imagem aprovada e não o arranjo mais barato. As telas não
mudam, e cada fase abaixo diz qual tela pinta (:data:`TELAS`):

1. **SENTADA** (``#mapear-entrada-a-entrada``) — sobre os aparelhos JÁ
   plugados que não têm lugar: «Onde fica esta entrada?», o aparelho como
   «espécie · caminho», as QUATRO respostas (:data:`FACES`), e «entrada N de
   M · sem sair da cadeira». A resposta de um HUB vale para tudo o que pende
   dele: no ensaio, quatro toques cobriam sete aparelhos. «Não sei onde
   fica» pula sem gravar e sem perguntar de novo.
2. **FIM** (``#mapear-entrada-a-entrada-fim``) — «Acabou a parte sem
   levantar.», sem contador. Quem já tem lugar para tudo abre a janela direto
   aqui. «Vou mostrar agora» é a única porta para a fase em pé.
3. **EM PÉ** (``#mapear-entrada-a-entrada-em-pe``) — sobre as entradas VAZIAS:
   quem usa encaixa o DualSense numa, o motor acha. A face NÃO se pergunta: toda
   entrada aprendida de pé é gravada em «Atrás do gabinete»
   (:data:`FACE_EM_PE`). O contador «entrada N de M» é refeito pela leitura de
   AGORA, e «Não alcanço» tira uma vaga da conta DE VEZ.

«Já chega por hoje» fecha em qualquer fase, e nada se perde: cada resposta já
foi ao disco.

SÓ UM CONTROLE DA SONY MARCA UMA PORTA
--------------------------------------

A R9 do produto: usar um controle no USB para ir de porta em porta. Aceitar
qualquer aparelho deixava uma re-enumeração (o ``-71``, o reset de porta da
ponte root) virar «a porta plugada». Marcam a entrada o DualSense, o Edge e o
DualShock 4 (``Aparelho.e_controle_da_sony``, D-3011-AS-ENTRADAS-SE-MEDEM-COM-
QUALQUER-CONTROLE-DA-SONY); o dongle e todo outro aparelho da Sony não marcam.

O VEREDITO SAI DO ``/sys``, NUNCA DA MÃO
----------------------------------------

O mesmo F-1 da janela de ontem: com o controle também pareado por rádio, o
pulso chega à mão pelo Bluetooth mesmo com o cabo inerte. Quem confirma é a
leitura dos NÓS de entrada (``entradas_do_gabinete``): um nó visto vazio que
passou a ter um DualSense.

O LUGAR, E NUNCA O ``hciN`` NEM A ORDEM DE CHEGADA
--------------------------------------------------

A chave gravada é o lugar (``utils/lugar``: o controlador PCI e a cadeia de
portas, a grafia do ``ID_PATH`` do udev), DENTRO da entrada
(``mapa.portas[N].lugar``; ``utils/maquina.entrada_do_lugar`` é a pergunta).
O número do barramento é ordem de subida dos xHCI e muda entre boots.

"VÊ NO UDEV" É LER A ÁRVORE QUE O UDEV LÊ
------------------------------------------

O projeto não tem ``pyudev``. O motor relê ``/sys/bus/usb/devices`` a cada
tique (``censo_do_barramento`` e ``entradas_do_gabinete``, os donos dessa
leitura), e SÓ enquanto a cerimônia está aberta: a regra de «nunca em tique» é
da aba montada, não da janela aberta de propósito.

E A LEITURA NUNCA É NO FIO DA JANELA (O-MAPEAR-NAO-CONGELA-A-JANELA-01,
26/09/2026). O censo lê ``product`` e ``bMaxPower``, e o kernel serve os dois
sob o lock do aparelho — o mesmo que ele segura enquanto enumera o DualSense
que acabou de ser encaixado. A leitura de 8 ms virava 5, 10 e 15 s, a janela
congelava e o COSMIC a derrubava. O tique pinta a última
foto (``foto_sem_esperar``) e a próxima leitura sai num fio próprio
(:class:`_VooDaLeitura`); a trava de cada dono guarda só a troca de estado,
nunca uma leitura.

ONDE GRAVA — UM DONO, E ELE JÁ EXISTIA
---------------------------------------

O ``maquina.json``, pelo ``lugar_declarado.declarar_a_maquina``, sem IPC:

* ``mapa.faces`` — o número na face;
* ``mapa.portas[número]`` — UM registro por entrada (A-ENTRADA-TEM-UM-
  REGISTRO-SO-01, 28/09/2026): o ``lugar`` do buraco, os ``nos``, o nome, a
  ligação e a velocidade. O caminho de barramento não se guarda: ele se
  calcula do lugar, com os controladores deste boot;
* ``mapa.fora`` — os lugares do «Não alcanço».

O QUE ELE NÃO FAZ
-----------------

* **Não escreve frase de tela.** A única palavra dele é o nome da porta —
  «Entrada 3», a palavra do produto (``D-A-PALAVRA-ENTRADA``) —, e o nome que
  quem usa der vence sempre.
* **Não fala com o daemon, nem com o rádio, nem com o BlueZ.** O ``Alias`` tem
  UM escritor, o ``bt_active_mode.sh``, que lê o nome do lugar deste mesmo
  ``maquina.json`` no tique do watchdog (ENTRADA-A-ENTRADA-02; a
  ``D-COSTURA-BLUEZ`` em ``docs/data/decisoes-de-produto.csv``).
* **O laço não inventa quinta resposta**: ele fica nas quatro; o fluxo único
  (``MapearAsPortas``) pergunta com os sete de :data:`LUGARES_DA_PORTA`.
"""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from hefesto_dualsense4unix.integrations.censo_do_barramento import (
    Aparelho,
    Censo,
    cadeia_de_hubs,
)
from hefesto_dualsense4unix.integrations.entradas_do_gabinete import (
    Furo,
    NoDeEntrada,
    entrada_de,
    furos,
)
from hefesto_dualsense4unix.integrations.lugar_declarado import (
    Recibo,
    declarar_a_maquina,
)
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.lugar import (
    FORMA_DO_CAMINHO,
    FORMA_DO_NO,
    caminho_do_lado_20,
    no_do_caminho,
)
from hefesto_dualsense4unix.utils.maquina import (
    CALCULADOS_DA_ENTRADA,
    MapaDaMesa,
    MaquinaConfig,
    PortaDeclarada,
    caminho_da_porta,
    caminho_do_no,
    caminhos_da_porta,
    caminhos_do_lugar,
    carregar_maquina,
    chave_do_adaptador,
    entrada_do_lugar,
    entradas_do_mapa,
    fundir_declaracao,
    lugar_da_entrada,
    lugar_de,
    lugar_do_caminho,
    lugar_do_no,
    partes_do_lugar,
)
from hefesto_dualsense4unix.utils.rotulo_da_entrada import (
    FACE_DO_HUB_DECLARADO as FACE_DO_HUB_DECLARADO,
)
from hefesto_dualsense4unix.utils.rotulo_da_entrada import (
    FRASE_DO_NOME_COMPRIDO,
    MAXIMO_DO_NOME_DA_ENTRADA,
    nome_que_vale,
)
from hefesto_dualsense4unix.utils.rotulo_da_entrada import (
    PALAVRA_DA_ENTRADA as PALAVRA_DA_ENTRADA,
)
from hefesto_dualsense4unix.utils.rotulo_da_entrada import na_frase as _na_frase
from hefesto_dualsense4unix.utils.rotulo_da_entrada import rotulo as _rotulo

logger = get_logger(__name__)


FACE_FRENTE = "Frente do gabinete"
FACE_ATRAS = "Atrás do gabinete"
FACE_HUB = "Num hub ou extensão"
FACE_ESCRIVANINHA = "Na escrivaninha"
FACES = (FACE_FRENTE, FACE_ATRAS, FACE_HUB, FACE_ESCRIVANINHA)

LUGAR_FRENTE = FACE_FRENTE
LUGAR_TRASEIRA = FACE_ATRAS
LUGAR_TOPO = "Topo do gabinete"
LUGAR_LATERAL = "Lateral do gabinete"
LUGAR_HUB = FACE_HUB
LUGAR_MONITOR = "No monitor"
LUGAR_OUTRO = "Outro lugar"
LUGARES_DA_PORTA = (
    LUGAR_FRENTE,
    LUGAR_TRASEIRA,
    LUGAR_TOPO,
    LUGAR_LATERAL,
    LUGAR_HUB,
    LUGAR_MONITOR,
    LUGAR_OUTRO,
)

FACE_QUE_E_PERTO = FACE_FRENTE
FACE_QUE_E_ALTO = FACE_HUB

FACE_EM_PE = FACE_ATRAS

LIGACOES_DECLARAVEIS = ("hub",)
TIPOS_DECLARAVEIS_DO_APARELHO = (
    "teclado", "mouse", "wifi", "webcam", "caixa_de_som", "outro",
)
_CHAVE_DO_MODELO = re.compile(r"^[0-9a-f]{4}:[0-9a-f]{4}$")
RECUSA_O_MODELO = "Este aparelho não diz o modelo."
RECUSA_O_TIPO = "Este tipo não é uma das respostas."
RECUSA_A_FACE = "Este lugar não é uma das respostas."
VELOCIDADES_DECLARAVEIS = (2, 3)

LETRA_DA_PONTA = "a"
_SO_DIGITOS = re.compile(r"^[0-9]{1,3}$")

RECUSA_A_MESMA_ENTRADA = "As duas são a mesma entrada."
RECUSA_FORA_DO_MAPA = "Esta entrada não está no mapa."
RECUSA_NENHUMA_MAPEADA = "Nenhuma das duas foi mapeada ainda."

RECUSA_O_APARELHO_JA_TEM_ENTRADA = "Este aparelho já está numa entrada."
RECUSA_A_ENTRADA_OCUPADA = "Esta entrada está ocupada agora."
RECUSA_O_APARELHO_SAIU = "Este aparelho não está plugado agora."
RECUSA_LIGACOES_DEMAIS = "Esta entrada já tem ligações demais."

PARADO = "parado"
SENTADA = "sentada"
FIM = "fim"
EM_PE = "em_pe"

TELAS: Mapping[str, str] = {
    SENTADA: "mapear-entrada-a-entrada",
    FIM: "mapear-entrada-a-entrada-fim",
    EM_PE: "mapear-entrada-a-entrada-em-pe",
}

MOTIVO_SEM_LUGAR = "sem_lugar"

ESPERA_SEM_CONTROLE_S = 30.0

_ENCAIXE_DE_FORA = "hotplug"

FOLEGO_DA_LEITURA_S = 1.0


def _num_fio_proprio(trabalho: Callable[[], None], nome: str) -> None:
    threading.Thread(target=trabalho, name=nome, daemon=True).start()


class _VooDaLeitura:
    """UMA leitura do ``/sys`` de cada vez, num fio próprio — quem pede não espera."""

    def __init__(
        self,
        ler: Callable[[], object],
        *,
        nome: str,
        fio: Callable[[Callable[[], None], str], None] | None = None,
    ) -> None:
        self._ler = ler
        self._nome = nome
        self._fio = fio or _num_fio_proprio
        self._trava = threading.Lock()
        self._desde: float | None = None

    def disparar(self) -> bool:
        """Pede a próxima leitura. ``False`` quando uma já está no ar."""
        with self._trava:
            if self._desde is not None:
                return False
            self._desde = time.monotonic()
        try:
            self._fio(self._voar, self._nome)
        except Exception:
            logger.debug("leitura_de_fundo_nao_saiu", nome=self._nome, exc_info=True)
            self._pousar()
            return False
        return True

    def no_ar(self) -> bool:
        return self._desde is not None

    def demorando(self) -> bool:
        """A leitura no ar passou do fôlego? É o kernel segurando o aparelho."""
        desde = self._desde
        return desde is not None and time.monotonic() - desde >= FOLEGO_DA_LEITURA_S

    def _voar(self) -> None:
        try:
            self._ler()
        except Exception:
            logger.debug("leitura_de_fundo_falhou", nome=self._nome, exc_info=True)
        finally:
            self._pousar()

    def _pousar(self) -> None:
        with self._trava:
            self._desde = None


@dataclass(frozen=True)
class PortaVista:
    """Um aparelho num lugar — e o que já se sabe daquele lugar."""

    lugar: str
    caminho: str
    vid: str = ""
    pid: str = ""
    especie: str = ""
    produto: str = ""
    e_dualsense: bool = False
    e_bluetooth: bool = False
    e_hub: bool = False
    entrada: str | None = None
    face: str | None = None
    nome: str | None = None

    def como_dicionario(self) -> dict[str, Any]:
        return {
            "lugar": self.lugar,
            "caminho": self.caminho,
            "vid": self.vid,
            "pid": self.pid,
            "especie": self.especie,
            "produto": self.produto,
            "e_dualsense": self.e_dualsense,
            "e_bluetooth": self.e_bluetooth,
            "e_hub": self.e_hub,
            "entrada": self.entrada,
            "face": self.face,
            "nome": self.nome,
        }


@dataclass(frozen=True)
class Pergunta:
    """Um passo da fase sentada — uma pergunta, um toque."""

    porta: PortaVista
    pendentes: tuple[PortaVista, ...] = ()

    def lugares(self) -> tuple[str, ...]:
        return (self.porta.lugar, *(p.lugar for p in self.pendentes))

    def como_dicionario(self) -> dict[str, Any]:
        return {
            **self.porta.como_dicionario(),
            "pendentes": [p.caminho for p in self.pendentes],
        }


@dataclass(frozen=True)
class Gravacao:
    """O que um gesto do usuário fez no disco. ``motivo`` é ``""`` quando gravou, e"""

    lugar: str
    entrada: str
    face: str
    gravou: bool
    motivo: str = ""
    entradas: tuple[str, ...] = ()

    def como_dicionario(self) -> dict[str, Any]:
        return {
            "lugar": self.lugar,
            "entrada": self.entrada,
            "face": self.face,
            "gravou": self.gravou,
            "motivo": self.motivo,
            "entradas": list(self.entradas),
        }


@dataclass(frozen=True)
class NomeDado:
    """O que :func:`dar_nome` fez (ou :func:`dar_nome_ao_adaptador`, e aí
    ``lugar`` é a chave do endereço): o nome no disco."""

    lugar: str
    nome: str | None
    gravou: bool
    motivo: str = ""


@dataclass(frozen=True)
class _Vaga:
    """Uma entrada VAZIA da fase em pé — o buraco, o lugar dele e se é de fora."""

    furo: Furo
    lugar: str
    de_fora: bool


class LacoDaEntrada:
    """O «Mapear Entrada a Entrada», nas três telas aprovadas. Sem GTK e sem IPC."""

    def __init__(
        self,
        *,
        ler: Callable[[], Censo] | None = None,
        entradas: Callable[[], Sequence[NoDeEntrada]] | None = None,
        carregar: Callable[[], MaquinaConfig] | None = None,
        gravar: Callable[[Mapping[str, Any]], Recibo] | None = None,
        fio: Callable[[Callable[[], None], str], None] | None = None,
    ) -> None:
        self._ler = ler or _ler_o_barramento
        self._entradas = entradas or _listar_as_entradas
        self._carregar = carregar or carregar_maquina
        self._gravar = gravar or declarar_a_maquina
        self._trava = threading.Lock()
        self._sessao = 0
        self._zerar(PARADO)
        self._pintada: dict[str, Any] = self._foto()
        self._voo = _VooDaLeitura(self.olhar, nome="entrada-a-entrada", fio=fio)

    def _zerar(self, fase: str) -> None:
        self._sessao += 1
        self._fase = fase
        self._ordem: list[str] = []
        self._perguntas: tuple[Pergunta, ...] = ()
        self._andadas = 0
        self._ja_perguntados: set[str] = set()
        self._primeiro: str | None = None
        self._referencia: set[str] = set()
        self._fora_hoje: set[str] = set()
        self._aprendidas = 0
        self._vagas: tuple[_Vaga, ...] = ()
        self._ultima: Gravacao | None = None
        self._feitas = 0


    def comecar(self, lugar: str | None = None) -> dict[str, Any]:
        """Abre a cerimônia na fase sentada — ou direto no fim, sem pergunta."""
        with self._trava:
            sessao = self._sessao
        censo = self._ler_o_censo()
        with self._trava:
            if self._sessao != sessao:
                return self._pintar()
            self._zerar(SENTADA)
            self._primeiro = lugar or None
            self._andar_sentada(censo)
            return self._pintar()

    def olhar(self) -> dict[str, Any]:
        """Um tique: relê o que a fase precisa e anda o laço. Parado e no fim,"""
        with self._trava:
            fase, sessao = self._fase, self._sessao
            if fase not in (SENTADA, EM_PE):
                return self._pintar()
        censo = self._ler_o_censo()
        lidas = self._ler_as_entradas() if fase == EM_PE else ()
        with self._trava:
            if self._sessao == sessao and self._fase == fase and not _nao_sei(censo):
                if fase == SENTADA:
                    self._andar_sentada(censo)
                elif lidas:
                    self._andar_em_pe(censo, lidas)
            return self._pintar()

    def foto_sem_esperar(self) -> dict[str, Any]:
        """O que o TIQUE pinta: a última foto, sem ler nada e sem tomar a trava."""
        if self._fase in (SENTADA, EM_PE):
            self._voo.disparar()
        return self._pintada

    def responder(self, face: str) -> Gravacao:
        """A resposta de produto para a pergunta da vez — grava na hora, e vale para o"""
        if face not in FACES:
            raise ValueError(f"{face!r} não é uma das quatro respostas")
        with self._trava:
            if self._fase != SENTADA or not self._perguntas:
                raise RuntimeError("não há pergunta para responder")
            sessao, clicada = self._sessao, self._perguntas[0]
        censo, lidas = self._ler_o_censo(), self._ler_as_entradas()
        with self._trava:
            aberta = self._sessao == sessao
            agora = [p for p in self._perguntas if p.porta.lugar == clicada.porta.lugar]
            da_vez = aberta and bool(agora)
            pergunta = agora[0] if da_vez else clicada
            if _nao_sei(censo):
                raise RuntimeError("o barramento não respondeu")
            presentes = {aparelho.nome_do_kernel for aparelho in censo.conectados()}
            if pergunta.porta.caminho not in presentes:
                if aberta and self._fase == SENTADA:
                    self._andar_sentada(censo)
                    self._pintar()
                raise RuntimeError("o aparelho da pergunta saiu do barramento")
            gravacao = _gravar_as_portas(
                [
                    (porta, _nos_do_aparelho(porta.caminho, lidas))
                    for porta in (pergunta.porta, *pergunta.pendentes)
                    if porta.caminho in presentes
                ],
                face,
                maquina=self._carregar(),
                gravar=self._gravar,
                controladores=_controladores(censo),
            )
            if not aberta:
                return gravacao
            self._ultima = gravacao
            if gravacao.gravou:
                self._feitas += len(gravacao.entradas)
                self._ja_perguntados.update(pergunta.lugares())
                if da_vez:
                    self._andadas += 1
                    lugar = pergunta.porta.lugar
                    self._perguntas = tuple(
                        p for p in self._perguntas if p.porta.lugar != lugar
                    )
                    if not self._perguntas and self._fase == SENTADA:
                        self._fase = FIM
            self._pintar()
            return gravacao

    def pular(self) -> dict[str, Any]:
        """«Não sei onde fica»: não grava, e não pergunta de novo nesta sessão."""
        with self._trava:
            if self._fase == SENTADA and self._perguntas:
                self._ja_perguntados.update(self._perguntas[0].lugares())
                self._perguntas = self._perguntas[1:]
                self._andadas += 1
                if not self._perguntas:
                    self._fase = FIM
            elif self._fase == EM_PE and self._vagas:
                self._fora_hoje.update(self._vagas[0].furo.nos)
                self._tirar_a_vaga_da_vez()
            return self._pintar()

    def levantar(self) -> dict[str, Any]:
        """«Vou mostrar agora»: guarda a leitura de agora como referência e"""
        with self._trava:
            if self._fase != FIM:
                raise RuntimeError("a fase em pé só começa no fim da fase sentada")
        censo, lidas = self._ler_o_censo(), self._ler_as_entradas()
        with self._trava:
            if self._fase != FIM:
                raise RuntimeError("a fase em pé só começa no fim da fase sentada")
            self._fase = EM_PE
            self._referencia = set()
            self._andar_em_pe(censo, lidas)
            return self._pintar()

    def nao_alcanco(self) -> dict[str, Any]:
        """«Não alcanço»: tira a vaga da vez da conta DE VEZ.

        Grava o lugar em ``mapa.fora`` — *"não vira dívida, não vira aviso, e o
        Hefesto não volta a perguntar"* — e diminui o TOTAL do contador, não o
        feito. A vaga tirada é a que o kernel menos diz ser de fora
        (``connect_type``), porque a tela não aponta uma: as que sobram são
        conectores internos que ninguém alcança. Se quem usa encaixar o DualSense
        numa vaga tirada, a leitura vence e a entrada é aprendida.
        """
        with self._trava:
            if self._fase != EM_PE or not self._vagas:
                raise RuntimeError("não há vaga para tirar da conta")
            vaga = self._vagas[0]
            if vaga.lugar:
                fora = [*self._carregar().mapa.fora, vaga.lugar]
                recibo = _gravar_no_mapa(
                    self._gravar, {"mapa": {"fora": list(dict.fromkeys(fora))}}
                )
                self._ultima = Gravacao(vaga.lugar, "", "", recibo.gravou, recibo.motivo)
                if not recibo.gravou:
                    logger.warning("entrada_a_entrada_fora_nao_gravou", motivo=recibo.motivo)
            else:
                self._ultima = Gravacao("", "", "", False, MOTIVO_SEM_LUGAR)
            self._fora_hoje.update(vaga.furo.nos)
            self._tirar_a_vaga_da_vez()
            return self._pintar()

    def parar(self) -> None:
        """«Já chega por hoje»: fecha, e nada se perde — cada resposta já foi."""
        with self._trava:
            self._zerar(PARADO)
            self._pintar()

    def estado(self) -> dict[str, Any]:
        """O que o piloto da aba 08 pinta. Não lê nada."""
        with self._trava:
            return self._foto()


    def _andar_sentada(self, censo: Censo) -> None:
        perguntas = _perguntas_sentadas(
            censo,
            self._carregar(),
            _controladores(censo),
            ja_perguntados=self._ja_perguntados,
        )
        por_lugar = {p.porta.lugar: p for p in perguntas}
        for lugar in por_lugar:
            if lugar not in self._ordem:
                self._ordem.append(lugar)
        if self._primeiro is not None:
            dona = next((p for p in perguntas if self._primeiro in p.lugares()), None)
            if dona is not None:
                self._ordem.remove(dona.porta.lugar)
                self._ordem.insert(0, dona.porta.lugar)
            self._primeiro = None
        self._perguntas = tuple(por_lugar[lugar] for lugar in self._ordem if lugar in por_lugar)
        if not self._perguntas:
            self._fase = FIM


    def _andar_em_pe(self, censo: Censo, lidas: Sequence[NoDeEntrada]) -> None:
        maquina = self._carregar()
        controladores = _controladores(censo)
        buracos = furos(lidas)

        for furo in buracos:
            if not set(furo.nos) & self._referencia:
                continue
            dualsense = _o_dualsense_no_furo(furo, censo)
            if dualsense is None or _o_furo_e_conhecido(furo, maquina, controladores):
                continue
            porta = _porta_vista(dualsense, maquina, controladores)
            gravacao = _gravar_as_portas(
                [(porta, furo.nos)],
                FACE_EM_PE,
                maquina=maquina,
                gravar=self._gravar,
                controladores=controladores,
            )
            self._ultima = gravacao
            self._referencia -= set(furo.nos)
            if gravacao.gravou:
                self._aprendidas += 1
                self._feitas += 1
                maquina = self._carregar()
            break

        vazios = [
            furo
            for furo in buracos
            if furo.vazio and not _o_furo_e_conhecido(furo, maquina, controladores)
        ]
        for furo in vazios:
            self._referencia.update(furo.nos)

        vagas: list[_Vaga] = []
        for furo in vazios:
            if set(furo.nos) & self._fora_hoje:
                continue
            lugar = _lugar_do_furo(furo, controladores)
            if lugar and lugar in maquina.mapa.fora:
                continue
            vagas.append(_Vaga(furo, lugar, furo.tipo_de_encaixe == _ENCAIXE_DE_FORA))
        self._vagas = tuple(sorted(vagas, key=lambda v: v.de_fora))
        if not self._vagas:
            self._fase = FIM

    def _tirar_a_vaga_da_vez(self) -> None:
        self._vagas = self._vagas[1:]
        if not self._vagas:
            self._fase = FIM


    def _ler_o_censo(self) -> Censo:
        try:
            return self._ler()
        except Exception:
            logger.debug("entrada_a_entrada_leitura_falhou", exc_info=True)
            return Censo()

    def _ler_as_entradas(self) -> tuple[NoDeEntrada, ...]:
        try:
            return tuple(self._entradas())
        except Exception:
            logger.debug("entrada_a_entrada_nos_falharam", exc_info=True)
            return ()

    def _pintar(self) -> dict[str, Any]:
        """A foto de agora vira a que o tique pinta. Chamada sob a trava."""
        self._pintada = self._foto()
        return self._pintada

    def _foto(self) -> dict[str, Any]:
        fase = self._fase
        pergunta = self._perguntas[0] if fase == SENTADA and self._perguntas else None
        passo: int | None = None
        total: int | None = None
        if fase == SENTADA:
            passo, total = self._andadas + 1, self._andadas + len(self._perguntas)
        elif fase == EM_PE:
            passo, total = self._aprendidas + 1, self._aprendidas + len(self._vagas)
        ultima = None if self._ultima is None else self._ultima.como_dicionario()
        return {
            "estado": fase,
            "tela": TELAS.get(fase),
            "passo": passo,
            "total": total,
            "pergunta": None if pergunta is None else pergunta.como_dicionario(),
            "face": FACE_EM_PE if fase == EM_PE else None,
            "feitas": self._feitas,
            "gravou": None if self._ultima is None else self._ultima.gravou,
            "ultima": ultima,  # (noqa-acento)
        }


def _perguntas_sentadas(
    censo: Censo,
    maquina: MaquinaConfig,
    controladores: Mapping[int, str],
    *,
    ja_perguntados: set[str],
) -> tuple[Pergunta, ...]:
    """As perguntas da fase sentada, na ordem do barramento."""
    grupos: dict[str, list[Aparelho]] = {}
    for aparelho in censo.conectados():
        if not (aparelho.nome_do_kernel and aparelho.devpath and aparelho.controlador_pci):
            continue
        grupos.setdefault(lugar_de(aparelho.controlador_pci, aparelho.devpath), []).append(
            aparelho
        )

    sem_lugar: dict[str, tuple[PortaVista, list[Aparelho]]] = {}
    for lugar, membros in grupos.items():
        if lugar in ja_perguntados:
            continue
        porta = _porta_vista(
            _o_lado_20(membros),
            maquina,
            controladores,
            e_hub=any(m.e_hub for m in membros),
        )
        if porta.entrada is None:
            sem_lugar[lugar] = (porta, membros)

    lugar_do_no_de = {m.no: lugar for lugar, (_, membros) in sem_lugar.items() for m in membros}

    def acima(lugar: str) -> set[str]:
        return {
            lugar_do_no_de[hub]
            for membro in sem_lugar[lugar][1]
            for hub in cadeia_de_hubs(censo, membro.no)
            if hub in lugar_do_no_de and lugar_do_no_de[hub] != lugar
        }

    cabeca: dict[str, str] = {}
    for lugar in sem_lugar:
        hubs = acima(lugar)
        cabeca[lugar] = next((h for h in hubs if not acima(h)), lugar) if hubs else lugar

    return tuple(
        Pergunta(
            porta=porta,
            pendentes=tuple(
                sem_lugar[outro][0]
                for outro in sem_lugar
                if outro != lugar and cabeca[outro] == lugar
            ),
        )
        for lugar, (porta, _) in sem_lugar.items()
        if cabeca[lugar] == lugar
    )


def _o_lado_20(membros: Sequence[Aparelho]) -> Aparelho:
    """Dos dois lados do mesmo buraco, o 2.0 — onde o DualSense enumera."""
    return min(membros, key=lambda a: (a.velocidade_mbps, a.busnum))


def _o_dualsense_no_furo(furo: Furo, censo: Censo) -> Aparelho | None:
    """O controle da Sony encaixado neste buraco — ``None`` para qualquer outro aparelho.

    SÓ UM CONTROLE DA SONY MARCA UMA PORTA (ENTRADA-A-ENTRADA-02, e a
    D-3011-AS-ENTRADAS-SE-MEDEM-COM-QUALQUER-CONTROLE-DA-SONY): o dongle que
    re-enumera numa vaga (o ``-71``, o reset de porta da ponte root) não é «a
    porta plugada».
    """
    nomes = {entrada.aparelho for entrada in furo.entradas if entrada.aparelho}
    for aparelho in censo.conectados():
        if (
            aparelho.nome_do_kernel in nomes
            and aparelho.e_controle_da_sony
            and aparelho.controlador_pci
            and aparelho.devpath
        ):
            return aparelho
    return None


def _lugar_do_furo(furo: Furo, controladores: Mapping[int, str]) -> str:
    """O lugar de um buraco: o do lado 2.0, onde o DualSense enumera.

    Os dois nós de um buraco USB 3 NÃO dão o mesmo lugar quando o controlador
    numera as duas raízes de jeitos diferentes. Medido no ensaio em 23/09:
    no ``0000:02:00.0``, ``usb1-port6`` é o par de ``usb2-port2``, e os dois
    lados são ``…-usb-0:6`` e ``…-usb-0:2`` (o udev publica o mesmo ``ID_PATH``
    para ``usb1-port2`` e ``usb2-port2`` — por isso existe o
    ``ID_PATH_WITH_USB_REVISION``). Exigir que os dois concordassem devolvia
    "não sei" para esses buracos: o «Não alcanço» não ia ao disco e a entrada
    aprendida voltava para a conta ao sair o cabo.

    O lado 2.0 é o de barramento MENOR: o xHCI registra a raiz 2.0 antes da
    3.x. É o lugar que o DualSense ganha ali (``_porta_vista``), e o único que
    não colide com o buraco vizinho.
    """
    nos = sorted(
        (no for no in furo.nos if caminho_do_no(no)),
        key=lambda no: int(caminho_do_no(no).partition("-")[0]),
    )
    return lugar_do_no(nos[0], controladores) if nos else ""


def _o_furo_e_conhecido(
    furo: Furo, maquina: MaquinaConfig, controladores: Mapping[int, str]
) -> bool:
    """Este buraco já é uma entrada do mapa? Pelo lugar, ou pelos nós."""
    lugar = _lugar_do_furo(furo, controladores)
    if lugar and _numero_conhecido(maquina, lugar, "", controladores) is not None:
        return True
    nos = set(furo.nos)
    return any(nos & set(porta.nos) for porta in maquina.mapa.portas.values() if not porta.lugar)


def _nos_do_aparelho(caminho: str, lidas: Sequence[NoDeEntrada]) -> tuple[str, ...]:
    """Os nós do buraco onde este aparelho está, pela leitura que já está na mão."""
    furo = entrada_de(caminho, lidas, real=_sem_link)
    return () if furo is None else tuple(furo.nos)


def _sem_link(_caminho: str) -> str:
    return ""


def _porta_vista(
    aparelho: Aparelho,
    maquina: MaquinaConfig,
    controladores: Mapping[int, str],
    *,
    e_hub: bool | None = None,
) -> PortaVista:
    """O aparelho, com o que o usuário já disse sobre aquele lugar."""
    lugar = lugar_de(aparelho.controlador_pci, aparelho.devpath)
    entrada = _numero_conhecido(maquina, lugar, aparelho.nome_do_kernel, controladores)
    return PortaVista(
        lugar=lugar,
        caminho=aparelho.nome_do_kernel,
        vid=aparelho.vid,
        pid=aparelho.pid,
        especie=aparelho.especie,
        produto=aparelho.produto,
        e_dualsense=aparelho.e_controle_da_sony,
        e_bluetooth=(aparelho.classe, aparelho.subclasse, aparelho.protocolo)
        == ("e0", "01", "01"),
        e_hub=aparelho.e_hub if e_hub is None else e_hub,
        entrada=entrada,
        face=None if entrada is None else _face_da_entrada(maquina.mapa, entrada),
        nome=None if entrada is None else nome_da_entrada(entrada, maquina=maquina),
    )


def _numero_conhecido(
    maquina: MaquinaConfig,
    lugar: str,
    caminho: str,
    controladores: Mapping[int, str],
) -> str | None:
    """O número que este lugar JÁ tem — ``None`` quando não tem nenhum."""
    numero = entrada_do_lugar(maquina, lugar)
    if numero is not None:
        return numero
    caminhos = {caminho, *caminhos_do_lugar(lugar, controladores)} - {""}
    achados = {
        achado
        for um in caminhos
        if (achado := _entrada_do_caminho(maquina, um, controladores, sem_lugar=True))
        is not None
    }
    return achados.pop() if len(achados) == 1 else None


def _gravar_as_portas(
    portas: Sequence[tuple[PortaVista, Sequence[str]]],
    face: str | None,
    *,
    maquina: MaquinaConfig,
    gravar: Callable[[Mapping[str, Any]], Recibo] = declarar_a_maquina,
    controladores: Mapping[int, str],
    nome: str | None = None,
    adotar: str | None = None,
) -> Gravacao:
    """A resposta de produto vira a entrada — numa gravação só, o hub e o que pende"""
    if face is not None and not _face_aceita(face, maquina):
        raise ValueError(f"{face!r} não é um lugar do gabinete que o produto conhece")
    validas = [
        (porta, nos)
        for porta, nos in portas
        if (partes := partes_do_lugar(porta.lugar)) is not None and partes[1]
    ]
    if not validas:
        lugar = portas[0][0].lugar if portas else ""
        return Gravacao(lugar, "", face or "", False, MOTIVO_SEM_LUGAR)

    mapa = maquina.mapa
    faces = [face_.model_dump(mode="json") for face_ in mapa.faces]
    usados = set(entradas_do_mapa(mapa))
    numeros: list[str] = []
    declaracao_das_portas: dict[str, Any] = {}
    fora = list(mapa.fora)
    face_final = face or ""
    for indice, (porta, nos) in enumerate(validas):
        numero = _numero_conhecido(maquina, porta.lugar, porta.caminho, controladores)
        adotada = False
        if numero is None and indice == 0 and adotar is not None and adotar not in numeros:
            numero, adotada = adotar, True
        if numero is None or numero in numeros:
            numero = _menor_livre(usados | set(numeros))
        numeros.append(numero)
        declarada = mapa.portas.get(numero)
        if face is None:
            if indice == 0:
                face_final = _face_da_entrada(mapa, numero) or ""
        elif declarada is not None and declarada.filha_de is not None:
            if indice == 0:
                face_final = _face_da_entrada(mapa, numero) or face
        else:
            _por_na_face(faces, face, numero)

        no_do_aparelho = no_do_caminho(porta.caminho)
        buraco = list(nos) or ([no_do_aparelho] if no_do_aparelho else [])
        declaracao_das_portas[numero] = {"lugar": porta.lugar, "nos": buraco}
        if adotada or (declarada is not None and declarada.sem_resposta):
            declaracao_das_portas[numero]["sem_resposta"] = None
        for outro, vizinha in mapa.portas.items():
            if outro in numeros:
                continue
            if vizinha.lugar == porta.lugar or (
                not vizinha.lugar and porta.caminho and caminho_da_porta(vizinha) == porta.caminho
            ):
                declaracao_das_portas[outro] = {"lugar": None, "nos": []}
            elif buraco and set(vizinha.nos) & set(buraco):
                declaracao_das_portas[outro] = {
                    "nos": [no for no in vizinha.nos if no not in buraco]
                }
        if face is not None and porta.lugar in fora:
            fora.remove(porta.lugar)
        if indice == 0 and nome is not None:
            declaracao_das_portas[numero]["nome"] = _o_nome_que_grava(numero, nome)

    declaracao_do_mapa: dict[str, Any] = {"faces": faces, "portas": declaracao_das_portas}
    if fora != list(mapa.fora):
        declaracao_do_mapa["fora"] = fora
    recibo = _gravar_no_mapa(gravar, {"mapa": declaracao_do_mapa})
    if not recibo.gravou:
        logger.warning("entrada_a_entrada_nao_gravou", motivo=recibo.motivo)
    return Gravacao(
        validas[0][0].lugar,
        numeros[0],
        face_final,
        recibo.gravou,
        recibo.motivo,
        tuple(numeros),
    )


def _face_aceita(face: str, maquina: MaquinaConfig) -> bool:
    """A face é uma das respostas do produto, uma que o usuário JÁ tem no mapa, ou"""
    if face in FACES or face in LUGARES_DA_PORTA:
        return True
    if face in faces_dos_hubs(maquina.mapa).values():
        return True
    return any(existente.nome == face for existente in maquina.mapa.faces)


def _gravar_no_mapa(
    gravar: Callable[[Mapping[str, Any]], Recibo],
    declaracao: Mapping[str, Any],
) -> Recibo:
    """O ÚNICO ponto deste módulo que escreve no disco — A-08-UM-MAPEAR-SO-01.

    Toda gravação do mapa das portas passa por aqui: a porta que o controle
    mostrou, o nome e o lugar da revisita, o «Não alcanço» e o
    ``dar_nome_ao_adaptador``.
    A régua (``tests/unit/test_a_08_um_mapear_so.py``) conta as chamadas ao
    gravador no fonte, e um segundo escritor reprova. O gravador é o
    ``lugar_declarado.declarar_a_maquina`` (sem IPC, a mesma porta de antes),
    ou o dublê da régua.

    NOTA DATADA (A-ENTRADA-TEM-UM-REGISTRO-SO-01, 28/09/2026): até aqui, com o
    ``maquina`` na mão, esta função levava junto o nome que ainda morava em
    ``lugares`` para a posição (a migração preguiçosa de 26/09). A migração
    agora é inteira e roda ao carregar (``utils/maquina.migrar_o_documento``).
    """
    return gravar(declaracao)


def _por_na_face(faces: list[dict[str, Any]], face: str, numero: str) -> None:
    """O número sai de toda outra face e entra no fim da fileira desta."""
    alvo = next((f for f in faces if f["nome"] == face), None)
    for existente in faces:
        if existente is not alvo:
            existente["portas"] = [n for n in existente["portas"] if n != numero]
    if alvo is None:
        alvo = {
            "nome": face,
            "portas": [],
            "perto": face == FACE_QUE_E_PERTO,
            "alto": face == FACE_QUE_E_ALTO,
        }
        faces.append(alvo)
    if numero not in alvo["portas"]:
        alvo["portas"].append(numero)


def _face_da_entrada(mapa: MapaDaMesa, numero: str) -> str | None:
    """A face em que este número está — a da entrada que hospeda, se extensão."""
    for face in mapa.faces:
        if numero in face.portas:
            return face.nome
    declarada = mapa.portas.get(numero)
    if declarada is not None and declarada.filha_de:
        for face in mapa.faces:
            if declarada.filha_de in face.portas:
                return face.nome
    return None


def nome_do_lugar(
    lugar: str,
    *,
    maquina: MaquinaConfig | None = None,
    controladores: Mapping[int, str] | None = None,
) -> str | None:
    """O nome desta porta: o que o usuário deu à entrada, ou «Entrada 3». ``None`` = não sei."""
    documento = maquina if maquina is not None else carregar_maquina()
    numero = entrada_do_lugar(documento, lugar)
    if numero is None:
        barramentos = (
            controladores if controladores is not None else _controladores_do_sistema()
        )
        numero = _numero_conhecido(documento, lugar, "", barramentos)
    if numero is None:
        return None
    return rotulo_do_numero(numero, maquina=documento)


def nome_da_porta(
    chave: str,
    *,
    maquina: MaquinaConfig | None = None,
    controladores: Mapping[int, str] | None = None,
    so_o_declarado: bool = False,
) -> str | None:
    """O nome da porta por QUALQUER das duas chaves da casa."""
    if not chave:
        return None
    documento = maquina if maquina is not None else carregar_maquina()
    partes = partes_do_lugar(chave)
    if partes is not None:
        nome = nome_do_lugar(chave, maquina=documento, controladores=controladores)
        if nome or so_o_declarado:
            return nome
        return _rotulo_de_reserva(
            partes[0],
            partes[1],
            controladores if controladores is not None else _controladores_do_sistema(),
        )
    barramentos = (
        controladores if controladores is not None else _controladores_do_sistema()
    )
    lugar = lugar_do_caminho(chave, barramentos)
    if lugar:
        nome = nome_do_lugar(lugar, maquina=documento, controladores=barramentos)
        if nome:
            return nome
    numero = _entrada_do_caminho(documento, chave, barramentos)
    if numero is not None:
        return rotulo_do_numero(numero, maquina=documento)
    if so_o_declarado or not FORMA_DO_CAMINHO.match(chave):
        return None
    busnum, _, devpath = chave.partition("-")
    return _rotulo_de_reserva(barramentos.get(int(busnum), ""), devpath, barramentos)


def nome_da_entrada(numero: str, *, maquina: MaquinaConfig) -> str | None:
    """O nome que o usuário deu à entrada ``numero`` — ``None`` quando não deu."""
    declarada = maquina.mapa.portas.get(numero)
    return nome_que_vale(numero, declarada.nome if declarada is not None else None)


def rotulo_do_numero(numero: str, *, maquina: MaquinaConfig | None = None) -> str | None:
    """«Meio» quando quem usa deu nome à entrada; «Entrada 3» quando não deu — ou"""
    if not numero:
        return None
    nome = nome_da_entrada(numero, maquina=maquina) if maquina is not None else None
    return _rotulo(numero, nome)


def rotulos_das_entradas(maquina: MaquinaConfig) -> dict[str, dict[str, str]]:
    """``{N: {"rotulo": «Meio», "naFrase": «entrada Meio»}}`` de cada entrada do mapa."""
    saida: dict[str, dict[str, str]] = {}
    for numero in _numeros_do_mapa(maquina.mapa):
        nome = nome_da_entrada(numero, maquina=maquina)
        saida[numero] = {"rotulo": _rotulo(numero, nome), "naFrase": _na_frase(numero, nome)}
    return saida


def _rotulo_de_reserva(
    controlador: str, devpath: str, controladores: Mapping[int, str]
) -> str | None:
    """O rótulo da porta sem nome e sem número — e o DESEMPATE — STORM-USB-02.

    O rótulo de reserva é o ``devpath``, como o desenho aprovado mostra
    («Entrada 4.1.4», TRANSPLANTE-DA-SECAO-01). Mas a entrada do PRÓPRIO
    computador — o ``devpath`` de um número só — se repete em todo controlador
    USB: cada hub-raiz numera as entradas dele a partir de 1. No ensaio, com
    dois controladores, o ``1-4`` (o adaptador do rádio) e o ``3-4`` (o hub)
    saíam os dois «Entrada 4», no doctor e na seção do rádio.

    O DONO DO NOME DESEMPATA: numa máquina com mais de um controlador, a entrada
    do computador leva o barramento na frente — «Entrada 1-4», «Entrada 3-4»,
    o caminho que o kernel dá (o do lado 2.0, onde o DualSense e os adaptadores
    enumeram: o ``4-4`` do lado 3.x é a mesma entrada que o ``3-4``). Atrás de
    um hub a cadeia já separa, e o rótulo continua o do desenho. Com UM
    controlador, ou sem saber de qual é, nada muda.
    """
    if not devpath:
        return None
    if "." not in devpath and len(set(controladores.values())) > 1:
        barramentos = sorted(n for n, dono in controladores.items() if dono == controlador)
        if barramentos:
            return rotulo_do_numero(f"{barramentos[0]}-{devpath}")
    return rotulo_do_numero(devpath)


def rotulo_da_entrada(
    lugar: str,
    *,
    maquina: MaquinaConfig | None = None,
    controladores: Mapping[int, str] | None = None,
) -> str | None:
    """O rótulo da entrada de um lugar: «Meio», «Entrada 3» ou «Entrada 4.1.4»."""
    partes = partes_do_lugar(lugar)
    if partes is None:
        return None
    documento = maquina if maquina is not None else carregar_maquina()
    barramentos = controladores if controladores is not None else _controladores_do_sistema()
    numero = _numero_conhecido(documento, lugar, "", barramentos)
    if numero is not None:
        return rotulo_do_numero(numero, maquina=documento)
    return _rotulo_de_reserva(partes[0], partes[1], barramentos)


def face_do_lugar(
    lugar: str,
    *,
    maquina: MaquinaConfig | None = None,
    controladores: Mapping[int, str] | None = None,
) -> str | None:
    """A face do gabinete em que esta porta está («Atrás do gabinete»), ou ``None``."""
    if partes_do_lugar(lugar) is None:
        return None
    documento = maquina if maquina is not None else carregar_maquina()
    barramentos = controladores if controladores is not None else _controladores_do_sistema()
    numero = _numero_conhecido(documento, lugar, "", barramentos)
    if numero is None:
        return None
    return next((f.nome for f in documento.mapa.faces if numero in f.portas), None)


def dar_nome_ao_adaptador(
    endereco: str,
    nome: str,
    *,
    gravar: Callable[[Mapping[str, Any]], Recibo] = declarar_a_maquina,
) -> NomeDado:
    """Grava o nome do ADAPTADOR, pelo endereço dele. Nome vazio apaga o nome."""
    chave = chave_do_adaptador(endereco)
    if chave is None:
        raise ValueError(f"{endereco!r} não é endereço de adaptador")
    limpo = nome.strip() or None
    recibo = _gravar_no_mapa(gravar, {"adaptadores": {chave: {"nome": limpo}}})
    return NomeDado(chave, limpo, recibo.gravou, recibo.motivo)


def declarar_a_ligacao(
    numero: str,
    liga: str | None,
    *,
    maquina: MaquinaConfig | None = None,
    gravar: Callable[[Mapping[str, Any]], Recibo] = declarar_a_maquina,
) -> Recibo:
    """«Direto» (``None``), «Hub» ou «Extensor» na entrada ``numero``."""
    if liga is not None and liga not in LIGACOES_DECLARAVEIS:
        raise ValueError(f"{liga!r} não é o que se declara numa entrada")
    return _declarar_na_entrada(numero, {"liga": liga}, maquina=maquina, gravar=gravar)


def declarar_o_extensor(
    numero: str,
    ligado: bool,
    *,
    maquina: MaquinaConfig | None = None,
    gravar: Callable[[Mapping[str, Any]], Recibo] = declarar_a_maquina,
) -> Recibo:
    """A chave «Extensor» da entrada ``numero``: separada do que está ligado na entrada.

    O-APARELHO-SE-CORRIGE-ONDE-SE-CLICA-01 (04/10/2026): *«marcar Extensor impede dizer que há
    um dispositivo BT ali»*. O extensor é da porta (há um cabo entre o buraco e o aparelho) e o
    kernel não o vê; quem sabe é o usuário. Ligado, pesa no arranjo (a entrada vira esticada para o
    motor); desligado, apaga a chave e a ponta que o desenho antigo guardava.
    """
    return _declarar_na_entrada(
        numero, {"extensor": True if ligado else None}, maquina=maquina, gravar=gravar)


def declarar_o_aparelho(
    modelo: str,
    *,
    tipo: str | None = None,
    apelido: str | None = None,
    maquina: MaquinaConfig | None = None,
    gravar: Callable[[Mapping[str, Any]], Recibo] = declarar_a_maquina,
) -> Recibo:
    """O tipo e o nome dados a um aparelho — pelo ``vid:pid``, o que sobrevive a replugar.

    O que a máquina mede (hub, velocidade, chip) não se edita; o que a máquina não vê é da pessoa
    (D-0410-QUEM-VENCE). ``None`` não diz nada; para apagar, :func:`voltar_ao_automatico`.
    """
    _ = maquina
    chave = modelo.strip().lower()
    if not _CHAVE_DO_MODELO.match(chave):
        raise ValueError(RECUSA_O_MODELO)
    campos: dict[str, Any] = {}
    if tipo is not None:
        if tipo not in TIPOS_DECLARAVEIS_DO_APARELHO:
            raise ValueError(RECUSA_O_TIPO)
        campos["tipo"] = tipo
    if apelido is not None:
        limpo = apelido.strip()
        if len(limpo) > MAXIMO_DO_NOME_DA_ENTRADA:
            raise ValueError(f"{FRASE_DO_NOME_COMPRIDO} ({len(limpo)} caracteres)")
        campos["apelido"] = limpo or None
    recibo = _gravar_no_mapa(gravar, {"mesa": {"radios": {chave: campos}}})
    if not recibo.gravou:
        logger.warning("aparelho_declarado_nao_gravou", motivo=recibo.motivo)
    return recibo


def voltar_ao_automatico(
    *,
    numero: str | None = None,
    modelo: str | None = None,
    maquina: MaquinaConfig | None = None,
    gravar: Callable[[Mapping[str, Any]], Recibo] = declarar_a_maquina,
) -> Recibo:
    """«Voltar ao automático»: tira o que o usuário disse do aparelho e da entrada dele.

    Do aparelho: o tipo e o nome (``mesa.radios``). Da entrada: a chave do extensor e o nome
    da entrada. A ligação (hub) e a velocidade ficam: são da porta, não do aparelho, e têm o
    botão próprio.
    """
    declaracao: dict[str, Any] = {}
    if modelo:
        chave = modelo.strip().lower()
        if not _CHAVE_DO_MODELO.match(chave):
            raise ValueError(RECUSA_O_MODELO)
        declaracao["mesa"] = {"radios": {chave: {"tipo": None, "apelido": None}}}
    if numero:
        documento = maquina if maquina is not None else carregar_maquina()
        if numero not in entradas_do_mapa(documento.mapa):
            raise ValueError(RECUSA_FORA_DO_MAPA)
        declaracao["mapa"] = {"portas": {numero: {"extensor": None, "nome": None}}}
    if not declaracao:
        raise ValueError(RECUSA_FORA_DO_MAPA)
    recibo = _gravar_no_mapa(gravar, declaracao)
    if not recibo.gravou:
        logger.warning("voltar_ao_automatico_nao_gravou", motivo=recibo.motivo)
    return recibo


def declarar_o_lugar_da_entrada(
    numero: str,
    face: str,
    *,
    maquina: MaquinaConfig | None = None,
    gravar: Callable[[Mapping[str, Any]], Recibo] = declarar_a_maquina,
) -> Recibo:
    """O «Lugar» de uma entrada que já existe: o número sai de toda outra face e entra nesta.

    A-ENTRADA-SEM-LUGAR-APARECE-NO-MAPA-01 (absorvida em 04/10/2026): o mesmo campo do Mapear,
    pelo mesmo dono (``_por_na_face``). Uma face fora das respostas do produto e das que o mapa
    já tem recusa, como no Mapear.
    """
    documento = maquina if maquina is not None else carregar_maquina()
    mapa = documento.mapa
    if numero not in entradas_do_mapa(mapa):
        raise ValueError(RECUSA_FORA_DO_MAPA)
    declarada = mapa.portas.get(numero)
    if declarada is not None and declarada.filha_de:
        raise ValueError(RECUSA_FORA_DO_MAPA)
    if not _face_aceita(face, documento):
        raise ValueError(RECUSA_A_FACE)
    faces = [f.model_dump(mode="json") for f in mapa.faces]
    _por_na_face(faces, face, numero)
    recibo = _gravar_no_mapa(gravar, {"mapa": {"faces": faces}})
    if not recibo.gravou:
        logger.warning("lugar_da_entrada_nao_gravou", motivo=recibo.motivo)
    return recibo


def declarar_a_velocidade(
    numero: str,
    usb: int,
    *,
    maquina: MaquinaConfig | None = None,
    gravar: Callable[[Mapping[str, Any]], Recibo] = declarar_a_maquina,
) -> Recibo:
    """USB 2.0 (``2``) ou USB 3.0 (``3``) na entrada ``numero`` — vence o firmware."""
    if usb not in VELOCIDADES_DECLARAVEIS:
        raise ValueError(f"{usb!r} não é uma velocidade que se declara")
    return _declarar_na_entrada(numero, {"usb": usb}, maquina=maquina, gravar=gravar)


def trocar_as_entradas(
    numero: str,
    outro: str,
    *,
    maquina: MaquinaConfig | None = None,
    gravar: Callable[[Mapping[str, Any]], Recibo] = declarar_a_maquina,
) -> Recibo:
    """«Trocar com…»: o buraco da ``numero`` e o da ``outro`` trocam de posição."""
    documento = maquina if maquina is not None else carregar_maquina()
    mapa = documento.mapa
    if numero == outro:
        raise ValueError(RECUSA_A_MESMA_ENTRADA)
    for um in (numero, outro):
        if (
            um not in entradas_do_mapa(mapa)
            or not _SO_DIGITOS.match(um)
            or (mapa.portas.get(um) is not None and mapa.portas[um].filha_de)
        ):
            raise ValueError(RECUSA_FORA_DO_MAPA)
    de_um, de_outro = mapa.portas.get(numero), mapa.portas.get(outro)
    if not any(p is not None and (p.lugar or p.nos) for p in (de_um, de_outro)):
        raise ValueError(RECUSA_NENHUMA_MAPEADA)

    portas: dict[str, Any] = {
        numero: _o_buraco(de_outro),
        outro: _o_buraco(de_um),
    }
    ponta_um, ponta_outro = ponta_do_extensor(numero), ponta_do_extensor(outro)
    if ponta_um and ponta_outro:
        cabo_um = _a_ponta_de(mapa, ponta_um, numero)
        cabo_outro = _a_ponta_de(mapa, ponta_outro, numero=outro)
        if cabo_um is not None or cabo_outro is not None:
            portas[ponta_outro] = _a_ponta_inteira(cabo_um, outro)
            portas[ponta_um] = _a_ponta_inteira(cabo_outro, numero)

    trocados = {numero: outro, outro: numero}
    if ponta_um and ponta_outro:
        trocados.update({ponta_um: ponta_outro, ponta_outro: ponta_um})
    nomes_dos_hubs = {
        FACE_DO_HUB_DECLARADO.format(numero=de): FACE_DO_HUB_DECLARADO.format(numero=para)
        for de, para in trocados.items()
    }
    faces = []
    for face in mapa.faces:
        corpo = face.model_dump(mode="json")
        corpo["nome"] = nomes_dos_hubs.get(face.nome, face.nome)
        faces.append(corpo)

    recibo = _gravar_no_mapa(gravar, {"mapa": {"faces": faces, "portas": portas}})
    if not recibo.gravou:
        logger.warning("troca_de_entradas_nao_gravou", motivo=recibo.motivo)
    return recibo


def ensinar_a_entrada(
    numero: str,
    caminho: str,
    *,
    maquina: MaquinaConfig | None = None,
    lidas: Sequence[NoDeEntrada] | None = None,
    gravar: Callable[[Mapping[str, Any]], Recibo] = declarar_a_maquina,
) -> Recibo:
    """ENSINAR: o nó em que o aparelho ``caminho`` está agora passa a ser da ``numero``.

    O-MAPA-QUE-O-USUARIO-CORRIGE-01 (D-2609-ENSINAR-GRAVA-O-NO). A função pega o aparelho
    que o mapa vê «fora do mapa» e clica a entrada em que ele está. Até aqui a
    página guardava isso só na memória, e a releitura o mostrava pendente de
    novo. É a cura universal da pista que o firmware não liga: os nós vêm da
    leitura de agora (:func:`_nos_do_aparelho` — o do aparelho e o ``peer``
    dele), e somam aos que a entrada já tinha. O ``lugar`` fica como estava:
    quem o grava é o Mapear, com o DualSense no buraco.

    Vale só para o aparelho que não está em entrada nenhuma — o que já está
    abre o editor da entrada, e quem corrige ali é o «Trocar com…». Recusa com
    ``ValueError`` e a frase do dono: :data:`RECUSA_FORA_DO_MAPA`,
    :data:`RECUSA_O_APARELHO_SAIU`, :data:`RECUSA_O_APARELHO_JA_TEM_ENTRADA`,
    :data:`RECUSA_A_ENTRADA_OCUPADA` e :data:`RECUSA_LIGACOES_DEMAIS` (o teto de
    nós do ``PortaDeclarada``).
    """
    documento = maquina if maquina is not None else carregar_maquina()
    mapa = documento.mapa
    if not _SO_DIGITOS.match(numero) or numero not in entradas_do_mapa(mapa):
        raise ValueError(RECUSA_FORA_DO_MAPA)
    lidos = tuple(lidas) if lidas is not None else _listar_as_entradas()
    novos = _nos_do_aparelho(caminho, lidos)
    if not novos:
        raise ValueError(RECUSA_O_APARELHO_SAIU)
    onde_mora = {caminho, *(caminho_do_no(no) for no in novos)}
    for outra, porta in mapa.portas.items():
        if outra != numero and set(novos) & set(porta.nos):
            raise ValueError(RECUSA_O_APARELHO_JA_TEM_ENTRADA)
        if outra != numero and caminho_da_porta(porta) in onde_mora - {""}:
            raise ValueError(RECUSA_O_APARELHO_JA_TEM_ENTRADA)
    vizinha = mapa.portas.get(numero) or PortaDeclarada()
    plugados = {e.no: e.aparelho for e in lidos if e.aparelho}
    if any(plugados.get(no) for no in set(vizinha.nos) - set(novos)):
        raise ValueError(RECUSA_A_ENTRADA_OCUPADA)
    nos = list(dict.fromkeys([*vizinha.nos, *novos]))
    try:
        PortaDeclarada(nos=nos)
    except ValueError:
        raise ValueError(RECUSA_LIGACOES_DEMAIS) from None
    recibo = _gravar_no_mapa(gravar, {"mapa": {"portas": {numero: {"nos": nos}}}})
    if not recibo.gravou:
        logger.warning("entrada_ensinada_nao_gravou", motivo=recibo.motivo)
    return recibo


def _o_buraco(porta: PortaDeclarada | None) -> dict[str, Any]:
    """O que é do buraco físico numa entrada — o que a troca leva junto."""
    if porta is None:
        return {"lugar": None, "nos": [], "liga": None, "extensor": None, "usb": None}
    return {"lugar": porta.lugar, "nos": list(porta.nos), "liga": porta.liga,
            "extensor": porta.extensor, "usb": porta.usb}


def _a_ponta_de(mapa: MapaDaMesa, ponta: str, numero: str) -> PortaDeclarada | None:
    """A entrada-filha ``ponta`` do extensor da ``numero``, ou ``None``."""
    vizinha = mapa.portas.get(ponta)
    return vizinha if vizinha is not None and vizinha.filha_de == numero else None


def _a_ponta_inteira(ponta: PortaDeclarada | None, filha_de: str) -> dict[str, Any]:
    """A ponta do extensor inteira, pendurada em ``filha_de`` — ou apagada."""
    if ponta is None:
        return {"lugar": None, "nos": [], "liga": None, "usb": None,
                "filha_de": None, "nome": None}
    corpo: dict[str, Any] = ponta.model_dump(mode="json", exclude=set(CALCULADOS_DA_ENTRADA))
    corpo["filha_de"] = filha_de
    corpo.setdefault("nos", [])
    return corpo


def dar_nome_a_entrada(
    numero: str,
    nome: str | None,
    *,
    maquina: MaquinaConfig | None = None,
    gravar: Callable[[Mapping[str, Any]], Recibo] = declarar_a_maquina,
) -> Recibo:
    """O nome dado à entrada ``numero`` — O-MAPA-QUE-O-USUARIO-CORRIGE-01."""
    vale = _o_nome_que_grava(numero, nome or "")
    return _declarar_na_entrada(numero, {"nome": vale}, maquina=maquina, gravar=gravar)


def _declarar_na_entrada(
    numero: str,
    campos: Mapping[str, Any],
    *,
    maquina: MaquinaConfig | None,
    gravar: Callable[[Mapping[str, Any]], Recibo],
) -> Recibo:
    """Os campos na ``mapa.portas[numero]``, se a entrada é do mapa do usuário — ou é"""
    documento = maquina if maquina is not None else carregar_maquina()
    mapa = documento.mapa
    if numero in entradas_do_mapa(mapa):
        declaracao: dict[str, Any] = {numero: dict(campos)}
    elif (mae := _mae_da_ponta(mapa, numero)) is not None:
        declaracao = {numero: {"filha_de": mae, **campos}}
    else:
        raise ValueError(f"o número {numero!r} não está no mapa desta máquina")
    ponta = ponta_do_extensor(numero)
    vizinha = mapa.portas.get(ponta) if ponta else None
    if (
        ponta
        and "extensor" in campos
        and campos["extensor"] is None
        and vizinha is not None
        and vizinha.filha_de == numero
        and not vizinha.lugar
        and not vizinha.nos
    ):
        declaracao[ponta] = {"filha_de": None, "liga": None, "extensor": None, "usb": None}
    recibo = _gravar_no_mapa(gravar, {"mapa": {"portas": declaracao}})
    if not recibo.gravou:
        logger.warning("entrada_declarada_nao_gravou", motivo=recibo.motivo)
    return recibo


def ponta_do_extensor(numero: str) -> str | None:
    """A entrada-filha que um extensor na entrada ``numero`` desenha, ou ``None``."""
    return f"{numero}{LETRA_DA_PONTA}" if _SO_DIGITOS.match(numero) else None


def _mae_da_ponta(mapa: MapaDaMesa, numero: str) -> str | None:
    """A entrada do mapa com extensor declarado cuja ponta é ``numero``."""
    for mae in entradas_do_mapa(mapa):
        porta = mapa.portas.get(mae)
        if porta is not None and porta.extensor and ponta_do_extensor(mae) == numero:
            return mae
    return None


@dataclass(frozen=True)
class Pendencia:
    """De qual entrada uma face do gabinete pende — D-2609-O-HUB-PENDE-DA-ENTRADA."""

    entrada: str
    lida: str | None = None
    declarada: bool = False
    barramento: str | None = None


def de_quem_pende(mapa: MapaDaMesa) -> dict[str, Pendencia]:
    """``nome da face -> Pendencia`` de cada face que pende de uma entrada.

    O-MAPA-QUE-O-USUARIO-CORRIGE-01 (D-2609-O-HUB-PENDE-DA-ENTRADA): identificar onde fica o hub.
    Uma função pura sobre o ``mapa`` do disco: lê o que o Mapear gravou (os caminhos e os nós), e
    por isso vale com o hub desplugado e em qualquer máquina.

    PELO BARRAMENTO, a face F pende da entrada E quando E não está em F, toda
    entrada de F que tem pontos DESCE de E (um ponto da entrada é um caminho de E, ou
    começa por ele e um ponto), pelo menos uma tem pontos, e E é a mais funda
    das que servem — com empate, de ninguém. Os caminhos de E são o
    ``caminho`` e o de cada nó; os pontos de X são o ``caminho`` e o hub de
    cada nó (``3-1.1-port4`` → ``3-1.1``).

    O QUE O USUÁRIO DECLAROU vence, face a face:

    1. a face com o nome :data:`FACE_DO_HUB_DECLARADO` de D pende de D (e a
       ``lida`` é a do barramento, se diverge);
    2. senão, a face que pende de E pelo barramento pende de E — a menos que
       o usuário tenha declarado UM hub D livre (sem face pelo nome e sem ser lido
       por face nenhuma) e só haja UMA face lida sem hub declarado: aí vale a
       do usuário, D, com a ``lida`` E;
    3. o hub declarado sem face ligada fica de fora daqui: é o desenho de
       quatro buracos (o hub desplugado, ou que o Mapear não viu).
    """
    todas = set(entradas_do_mapa(mapa))
    caminhos = {numero: _caminhos_da_entrada(mapa, numero) for numero in todas}
    pelo_barramento: dict[str, str] = {}
    for face in mapa.faces:
        dona = _a_entrada_de_que_desce(mapa, face.portas, todas, caminhos)
        if dona is not None:
            pelo_barramento[face.nome] = dona
    declarados = [
        numero for numero in _numeros_do_mapa(mapa)
        if (porta := mapa.portas.get(numero)) is not None and porta.liga == "hub"
    ]
    pelo_nome = {
        FACE_DO_HUB_DECLARADO.format(numero=numero): numero
        for numero in _numeros_do_mapa(mapa)
    }
    saida: dict[str, Pendencia] = {}
    for face in mapa.faces:
        if face.nome in pelo_nome:
            vizinha = pelo_nome[face.nome]
            lida = pelo_barramento.get(face.nome)
            saida[face.nome] = Pendencia(
                vizinha, lida if lida not in (None, vizinha) else None, True, lida)
    lidas_sem_hub = [
        nome for nome, lida in pelo_barramento.items()
        if nome not in saida and lida not in declarados
    ]
    ligados = {p.entrada for p in saida.values()} | set(pelo_barramento.values())
    livres = [numero for numero in declarados if numero not in ligados]
    for nome, lida in pelo_barramento.items():
        if nome in saida:
            continue
        if len(livres) == 1 and lidas_sem_hub == [nome]:
            saida[nome] = Pendencia(livres[0], lida, True, lida)
        else:
            saida[nome] = Pendencia(lida, None, lida in declarados, lida)
    return saida


def _caminhos_da_entrada(mapa: MapaDaMesa, numero: str) -> set[str]:
    porta = mapa.portas.get(numero)
    if porta is None:
        return set()
    achados = {porta.caminho or ""} | {caminho_do_no(no) for no in porta.nos}
    return achados - {""}


def _pontos_da_entrada(mapa: MapaDaMesa, numero: str) -> set[str]:
    porta = mapa.portas.get(numero)
    if porta is None:
        return set()
    achados = {porta.caminho or ""}
    for no in porta.nos:
        casado = FORMA_DO_NO.match(no)
        if casado is not None and not casado.group("hub").startswith("usb"):
            achados.add(casado.group("hub"))
    return achados - {""}


def _desce(pontos: set[str], de: set[str]) -> bool:
    return any(ponto == c or ponto.startswith(c + ".") for ponto in pontos for c in de)


def _a_profundidade(caminhos: set[str]) -> int:
    return max((c.partition("-")[2].count(".") for c in caminhos), default=-1)


def _a_entrada_de_que_desce(
    mapa: MapaDaMesa,
    portas_da_face: Sequence[str],
    todas: set[str],
    caminhos: Mapping[str, set[str]],
) -> str | None:
    """A entrada de que TODA a face desce pelo barramento — ou ``None``."""
    pontos = {n: _pontos_da_entrada(mapa, n) for n in portas_da_face}
    com_pontos = [n for n in portas_da_face if pontos[n]]
    if not com_pontos:
        return None
    servem = [
        e for e in sorted(todas - set(portas_da_face))
        if caminhos.get(e) and all(_desce(pontos[x], caminhos[e]) for x in com_pontos)
    ]
    if not servem:
        return None
    funda = max(_a_profundidade(caminhos[e]) for e in servem)
    mais_fundas = [e for e in servem if _a_profundidade(caminhos[e]) == funda]
    return mais_fundas[0] if len(mais_fundas) == 1 else None


def faces_dos_hubs(mapa: MapaDaMesa) -> dict[str, str]:
    """``número da entrada -> nome da face`` de cada hub declarado, na ordem do desenho."""
    return {
        numero: FACE_DO_HUB_DECLARADO.format(numero=numero)
        for numero in _numeros_do_mapa(mapa)
        if (porta := mapa.portas.get(numero)) is not None and porta.liga == "hub"
    }


def _usb_da_porta(
    medido: Any, declarada: int | None, censo: Censo | None, nos: Sequence[str] = ()
) -> tuple[str, str]:
    """``(USB 3.0 | USB 2.0 | "", de onde)`` de uma porta do Mapear."""
    from hefesto_dualsense4unix.integrations import mapa_das_portas as junta

    placa = {junta.USB_3: True, junta.USB_2: False}.get(medido.usb)
    rapido, de_onde = junta.velocidade_da_entrada(
        placa,
        declarada,
        censo is not None and junta.aparelho_usb3_na_entrada(nos, censo),
    )
    if rapido is None:
        return "", de_onde
    return (junta.USB_3 if rapido else junta.USB_2), de_onde


ESPERANDO = "esperando"
NA_PORTA = "porta"

_CHAVE_DA_ULTIMA = "ultima"  # (noqa-acento)

RAIZ_BT_PADRAO = "/sys/class/bluetooth"


@dataclass(frozen=True)
class PortaDoMapa:
    """Uma porta do mapa: o que o usuário declarou e o que o ``/sys`` diz agora."""

    chave: str
    numero: str | None = None
    nome: str | None = None
    rotulo: str | None = None
    lugar_no_gabinete: str | None = None
    lugar: str = ""
    caminho: str = ""
    nos: tuple[str, ...] = ()
    fora: bool = False
    usb: str = ""
    usb_de: str = ""
    controlador: str = ""
    hub: str = ""
    hub_produto: str = ""
    encaixe: str = ""
    ocupada: bool | None = None
    aparelho: str = ""
    especie: str = ""
    produto: str = ""
    e_dualsense: bool = False
    e_bluetooth: bool = False
    bluetooth: str = ""
    storm: int | None = None
    sem_resposta: bool = False

    def como_dicionario(self) -> dict[str, Any]:
        from dataclasses import asdict

        saida = asdict(self)
        saida["nos"] = list(self.nos)
        return saida


@dataclass(frozen=True)
class MapaDasPortas:
    """O mapa inteiro, pelo nome único que todo leitor pede."""

    portas: tuple[PortaDoMapa, ...] = ()
    bluetooth_sem_porta: int = 0
    lugares: tuple[str, ...] = LUGARES_DA_PORTA

    def porta(self, chave: str) -> PortaDoMapa | None:
        """A porta pela chave, pelo número ou pelo lugar — ``None`` se nenhuma."""
        if not chave:
            return None
        return next(
            (p for p in self.portas if chave in (p.chave, p.numero, p.lugar)), None
        )

    def como_dicionario(self) -> dict[str, Any]:
        return {
            "portas": [p.como_dicionario() for p in self.portas],
            "bluetooth_sem_porta": self.bluetooth_sem_porta,
            "lugares": list(self.lugares),
        }


def ler_o_mapa(
    *,
    maquina: MaquinaConfig | None = None,
    censo: Censo | None = None,
    entradas: Sequence[NoDeEntrada] | None = None,
    raiz_usb: str | None = None,
    adaptadores: Sequence[Any] | None = None,
    raiz_bt: str = RAIZ_BT_PADRAO,
    storm: Mapping[str, int] | None = None,
    medir_storm: bool = True,
    incluir: Sequence[Sequence[str]] = (),
) -> MapaDasPortas:
    """O MAPA DAS PORTAS — o nome único que a tela, o Check-up, Rádio e"""
    from hefesto_dualsense4unix.integrations import mapa_das_portas as junta

    documento = maquina if maquina is not None else carregar_maquina()
    if raiz_usb is None:
        lido = censo if censo is not None else _ler_o_barramento()
        lidas = tuple(entradas) if entradas is not None else _listar_as_entradas()
        do_sistema = True
    else:
        from hefesto_dualsense4unix.integrations.censo_do_barramento import (
            ler_o_barramento,
        )
        from hefesto_dualsense4unix.integrations.entradas_do_gabinete import (
            listar_entradas,
        )

        lido = censo if censo is not None else ler_o_barramento(raiz_usb=raiz_usb)
        lidas = (
            tuple(entradas) if entradas is not None else listar_entradas(raiz_usb=raiz_usb)
        )
        do_sistema = False
    if storm is None and medir_storm and do_sistema:
        storm = _storm_do_log()
    controladores = _controladores(lido)
    buracos = furos(lidas)

    def fatos(nos: Sequence[str]) -> Any:
        return junta.fatos_do_buraco(nos, lidas, lido, controladores, storm=storm)

    portas: list[PortaDoMapa] = []
    vistos: set[tuple[str, ...]] = set()
    fora_de_alcance = set(documento.mapa.fora)
    for numero in _numeros_do_mapa(documento.mapa):
        furo = _furo_da_entrada(numero, documento, buracos, controladores)
        declarada = documento.mapa.portas.get(numero)
        amarrado = lugar_da_entrada(documento, numero)
        lugar = amarrado or (_lugar_do_furo(furo, controladores) if furo else "")
        nos = tuple(furo.nos) if furo else tuple(declarada.nos if declarada else ())
        medido = fatos(nos)
        if furo is not None:
            vistos.add(tuple(furo.nos))
        nome = nome_da_entrada(numero, maquina=documento)
        caminho = medido.aparelho or (
            caminho_da_porta(declarada, controladores) if declarada is not None else "")
        portas.append(
            _porta_do_mapa(
                numero,
                numero=numero,
                nome=nome,
                rotulo=_rotulo(numero, nome),
                face=_face_da_entrada(documento.mapa, numero),
                lugar=lugar,
                caminho=caminho,
                nos=nos,
                fora=bool(lugar) and lugar in fora_de_alcance,
                medido=medido,
                usb=_usb_da_porta(medido, declarada.usb if declarada else None, lido, nos),
                sem_resposta=bool(declarada and declarada.sem_resposta),
            )
        )

    extras = {tuple(nos) for nos in incluir if nos}
    for furo in buracos:
        chave_do_furo = tuple(furo.nos)
        if chave_do_furo in vistos:
            continue
        if not furo.aparelho and not (set(chave_do_furo) & {n for e in extras for n in e}):
            continue
        lugar = _lugar_do_furo(furo, controladores)
        if not lugar:
            continue
        vistos.add(chave_do_furo)
        medido = fatos(chave_do_furo)
        portas.append(
            _porta_do_mapa(
                lugar,
                numero=None,
                nome=None,
                rotulo=rotulo_da_entrada(lugar, maquina=documento, controladores=controladores),
                face=None,
                lugar=lugar,
                caminho=medido.aparelho,
                nos=chave_do_furo,
                fora=lugar in fora_de_alcance,
                medido=medido,
            )
        )

    listados = {p.lugar for p in portas if p.lugar}
    for lugar in documento.mapa.fora:
        if lugar in listados:
            continue
        furo_do_lugar = next(
            (
                f
                for f in buracos
                if tuple(f.nos) not in vistos and _lugar_do_furo(f, controladores) == lugar
            ),
            None,
        )
        nos_do_lugar = tuple(furo_do_lugar.nos) if furo_do_lugar is not None else ()
        if nos_do_lugar:
            vistos.add(nos_do_lugar)
        medido = fatos(nos_do_lugar)
        portas.append(
            _porta_do_mapa(
                lugar,
                numero=None,
                nome=None,
                rotulo=rotulo_da_entrada(lugar, maquina=documento, controladores=controladores),
                face=None,
                lugar=lugar,
                caminho=medido.aparelho,
                nos=nos_do_lugar,
                fora=True,
                medido=medido,
            )
        )

    if adaptadores is None:
        adaptadores = _adaptadores_do_sistema(raiz_bt)
    sem_porta = sum(1 for a in adaptadores if not str(getattr(a, "no", "") or ""))
    vizinha = tuple(
        dict.fromkeys(
            [f.nome for f in documento.mapa.faces if f.nome not in LUGARES_DA_PORTA]
            + list(faces_dos_hubs(documento.mapa).values())
        )
    )
    return MapaDasPortas(
        portas=tuple(portas),
        bluetooth_sem_porta=sem_porta,
        lugares=LUGARES_DA_PORTA + vizinha,
    )


class MapearAsPortas:
    """O fluxo ÚNICO do mapa das portas — a primeira vez e a revisita.

    Sem GTK e sem IPC, como o laço: tudo o que lê entra por argumento, com o
    default do sistema, e a gravação é :func:`_gravar_no_mapa`.

    O GESTO DO USUÁRIO: ``abrir`` → quem usa encaixa o controle numa porta → o tique
    (``foto_sem_esperar``, que pede o ``olhar`` num fio próprio) acha a porta
    que ele acabou de mostrar e essa porta vira a PORTA DA VEZ, com o medido e o que
    já se sabe da porta → ``gravar(nome=…, lugar=…)`` → quem usa leva o controle para
    a próxima. ``gravar(chave=…)`` é o mesmo gesto para uma porta da lista
    (renomear e reposicionar sem encaixar nada). ``comecar`` é o ``abrir`` com
    a primeira leitura na hora, para quem pode esperar o ``/sys``.

    SÓ UM CONTROLE DA SONY MOSTRA UMA PORTA, pela mesma razão do laço: um dongle que
    re-enumera (o -71) não é «a porta plugada». E a porta da vez é a
    que APARECEU: com dois controles já no cabo (a mesa de quatro), o que
    estava encaixado antes de o fluxo começar não conta — só se for o único.

    O TIQUE NÃO ESPERA O ``/sys`` (O-MAPEAR-NAO-CONGELA-A-JANELA-01, queixa de 26/09: o Mapear
    entradas fechava o app). Trocar
    o controle de entrada com a tela aberta fazia o kernel segurar o lock do
    aparelho enquanto enumerava, o censo esperava o lock no ``bMaxPower``, e a
    janela esperava o censo: 5, 10 e 15 s. Agora a leitura é de um fio próprio
    e a trava guarda só a troca de estado — um «Terminar» nunca espera o
    ``/sys``.
    """

    def __init__(
        self,
        *,
        ler: Callable[[], Censo] | None = None,
        entradas: Callable[[], Sequence[NoDeEntrada]] | None = None,
        carregar: Callable[[], MaquinaConfig] | None = None,
        gravar: Callable[[Mapping[str, Any]], Recibo] | None = None,
        storm: Mapping[str, int] | None = None,
        adaptadores: Callable[[], Sequence[Any]] | None = None,
        fio: Callable[[Callable[[], None], str], None] | None = None,
        relogio: Callable[[], float] | None = None,
    ) -> None:
        self._relogio = relogio or time.monotonic
        self._espera_desde: float | None = None
        self._ler = ler or _ler_o_barramento
        self._entradas = entradas or _listar_as_entradas
        self._carregar = carregar or carregar_maquina
        self._gravar = gravar or declarar_a_maquina
        self._storm_dado = storm
        self._adaptadores = adaptadores or (lambda: _adaptadores_do_sistema(RAIZ_BT_PADRAO))
        self._trava = threading.Lock()
        self._fase = PARADO
        self._antes: frozenset[tuple[str, ...]] = frozenset()
        self._da_vez: tuple[str, ...] = ()
        self._storm: Mapping[str, int] | None = None
        self._storm_lido = False
        self._ultima: Gravacao | None = None
        self._feitas = 0
        self._sessao = 0
        self._primeira = False
        self._pintada: dict[str, Any] | None = None
        self._voo = _VooDaLeitura(self.olhar, nome="mapear-as-portas", fio=fio)


    def abrir(self) -> None:
        """Abre o fluxo SEM ler nada — o gesto da tela. A primeira leitura"""
        with self._trava:
            self._fase = ESPERANDO
            self._da_vez = ()
            self._antes = frozenset()
            self._ultima = None
            self._feitas = 0
            self._storm = None
            self._storm_lido = False
            self._primeira = True
            self._sessao += 1
            self._pintada = None
            self._espera_desde = self._relogio()

    def comecar(self) -> dict[str, Any]:
        """Abre o fluxo e lê na hora. Se UM DualSense já está numa porta, essa é
        a da vez. Quem chama espera o ``/sys``; a tela usa :meth:`abrir`."""
        self.abrir()
        return self.olhar()

    def olhar(self) -> dict[str, Any]:
        """Um tique: a porta em que o DualSense acabou de aparecer vira a da vez.

        Parado, não lê nada. A leitura que não respondeu não anda o fluxo —
        "não sei" não é "o controle saiu". A leitura é FORA da trava, e a que
        voltar de outra sessão (a janela fechou ou reabriu no meio) não anda nada.
        """
        with self._trava:
            if self._fase == PARADO:
                return self._foto_parada()
            sessao, ler_o_log = self._sessao, not self._storm_lido
        storm = self._ler_o_storm() if ler_o_log else None
        censo, lidas, adaptadores = self._ler_o_sys()
        with self._trava:
            if self._sessao != sessao or self._fase == PARADO:
                return self._foto_de_agora()
            if ler_o_log and not self._storm_lido:
                self._storm, self._storm_lido = storm, True
            self._andar(censo, lidas)
            self._pintada = self._foto(censo, lidas, adaptadores)
            return self._com_a_espera(self._pintada)

    def gravar(
        self,
        *,
        chave: str | None = None,
        nome: str | None = None,
        lugar: str | None = None,
    ) -> Gravacao:
        """Grava o nome e o lugar no gabinete da porta — numa gravação só.

        ``chave`` ``None`` é a porta da vez; senão, a ``chave`` (ou o número,
        ou o lugar) de uma porta de :func:`ler_o_mapa`. ``nome`` ``None`` não
        mexe no nome, ``""`` apaga; ``lugar`` ``None`` mantém o lugar que a
        porta já tinha. Só o nome, numa porta sem lugar no gabinete, grava só
        o nome: o número e a face nascem quando quem usa disser onde fica.

        A PORTA DA VEZ É A DA LEITURA DESTE GESTO, e não a da última foto: com
        o ``/sys`` lento (o kernel enumerando o controle que acabou de
        mudar de porta), a tela pode ainda mostrar a porta de antes quando quem usa
        salva. O gesto lê de novo e anda o fluxo antes de escolher — o nome vai
        para onde o DualSense está. E o «Terminar» que chegar durante essa
        leitura não apaga o Salvar que o usuário clicou antes: vale a porta da vez do
        clique, e nada se perde.

        Levanta ``ValueError`` quando o gesto chega errado (um lugar que o
        produto não conhece) e
        ``RuntimeError`` quando não há porta (nenhuma da vez, chave que não
        existe): o tratador da aba devolve os dois como recusa.

        SEM NOME E SEM LUGAR NÃO É RECUSA (29/09/2026,
        O-MAPEAR-LISTA-O-QUE-JA-FOI-MAPEADO-01): é o «deixe vazia para ser
        enumerada» da frase do produto. A porta sem número nasce numerada, fora de
        toda face; a que já tem número não muda (:func:`_gravar_a_porta`).
        """
        with self._trava:
            sessao, da_vez = self._sessao, self._da_vez
        censo, lidas, adaptadores = self._ler_o_sys()
        with self._trava:
            maquina = self._carregar()
            if lugar is not None and not _face_aceita(lugar, maquina):
                raise ValueError(f"{lugar!r} não é um lugar do gabinete que o produto conhece")
            aberto = self._sessao == sessao and self._fase != PARADO
            if chave is None and aberto:
                self._andar(censo, lidas)
            if aberto:
                da_vez = self._da_vez
            mapa = ler_o_mapa(
                maquina=maquina,
                censo=censo,
                entradas=lidas,
                adaptadores=(),
                storm={},
                incluir=(da_vez,) if da_vez else (),
            )
            if chave is None:
                if not da_vez:
                    raise RuntimeError("não há porta da vez: encaixe o controle numa porta")
                porta = next((p for p in mapa.portas if set(p.nos) & set(da_vez)), None)
            else:
                porta = mapa.porta(chave)
            if porta is None:
                raise RuntimeError("não achei essa porta no mapa")
            face = lugar if lugar is not None else porta.lugar_no_gabinete
            gravacao = _gravar_a_porta(
                porta,
                face,
                nome,
                maquina=maquina,
                lidas=lidas,
                gravar=self._gravar,
                controladores=_controladores(censo),
                da_vez=chave is None,
                adotar=_a_sem_resposta_de(maquina, nome) if chave is None else None,
            )
            self._ultima = gravacao
            if gravacao.gravou:
                self._feitas += 1
            if aberto:
                self._pintada = self._foto(censo, lidas, adaptadores)
            return gravacao

    def parar(self) -> None:
        """Fecha. Nada se perde: cada porta já foi ao disco quando foi gravada."""
        with self._trava:
            self._fase = PARADO
            self._da_vez = ()
            self._antes = frozenset()
            self._primeira = False
            self._sessao += 1
            self._pintada = None

    def estado(self) -> dict[str, Any]:
        """O que a tela pintaria, relendo o mapa agora (o fluxo aberto é de"""
        with self._trava:
            if self._fase == PARADO:
                return self._foto_parada()
            sessao = self._sessao
        censo, lidas, adaptadores = self._ler_o_sys()
        with self._trava:
            if self._sessao != sessao or self._fase == PARADO:
                return self._foto_de_agora()
            return self._com_a_espera(self._foto(censo, lidas, adaptadores))

    def foto_sem_esperar(self) -> dict[str, Any]:
        """O que o TIQUE pinta — não lê o ``/sys`` e não toma a trava."""
        if self._fase == PARADO:
            return self._foto_parada()
        self._voo.disparar()
        return self._foto_de_agora()

    def esperar_de_novo(self) -> None:
        """Volta a esperar um controle novo, do zero: o gesto «Salvar e ir para a próxima» e o
        «Tentar de novo». A porta da vez sai da tela e a contagem do meio minuto recomeça."""
        with self._trava:
            self._esperar_de_novo()

    def anotar_sem_resposta(
        self, *, nome: str | None = None, lugar: str | None = None
    ) -> Gravacao:
        """Guarda a entrada que não respondeu: o número, o nome e a face, sem endereço do sistema.

        Quem usa encaixou o controle, esperou, e nada chegou: não há ``lugar`` nem ``nos`` a
        gravar, e a entrada fica marcada ``sem_resposta`` até a primeira medida de verdade, que
        adota o número pelo mesmo nome. O mesmo nome anotado de novo atualiza a mesma entrada.
        Levanta ``ValueError`` para um lugar que o produto não conhece.
        """
        with self._trava:
            maquina = self._carregar()
            if lugar is not None and not _face_aceita(lugar, maquina):
                raise ValueError(f"{lugar!r} não é um lugar do gabinete que o produto conhece")
            gravacao = _gravar_a_sem_resposta(
                nome, lugar, maquina=maquina, gravar=self._gravar
            )
            self._ultima = gravacao
            if gravacao.gravou:
                self._feitas += 1
            self._esperar_de_novo()
            return gravacao


    def _andar(self, censo: Censo, lidas: Sequence[NoDeEntrada]) -> None:
        """Um passo do fluxo com uma leitura nova. Chamada sob a trava."""
        if _nao_sei(censo) or not lidas:
            return
        agora = _buracos_com_dualsense(censo, lidas)
        if self._primeira:
            self._primeira = False
            if len(agora) == 1:
                self._da_vez = agora[0]
                self._fase = NA_PORTA
        else:
            novos = [nos for nos in agora if nos not in self._antes]
            if novos:
                self._da_vez = novos[0]
                self._fase = NA_PORTA
        self._antes = frozenset(agora)

    def _esperar_de_novo(self) -> None:
        """Chamada sob a trava."""
        if self._fase == PARADO:
            return
        self._fase = ESPERANDO
        self._da_vez = ()
        self._espera_desde = self._relogio()
        if self._pintada is not None:
            self._pintada = {**self._pintada, "estado": ESPERANDO, "porta": None}

    def _calada_agora(self) -> bool:
        """Meio minuto esperando um controle novo, sem nenhum chegar."""
        desde = self._espera_desde
        return (
            self._fase == ESPERANDO
            and desde is not None
            and self._relogio() - desde >= ESPERA_SEM_CONTROLE_S
        )

    def _com_a_espera(self, foto: dict[str, Any]) -> dict[str, Any]:
        return {**foto, "calada": self._calada_agora()}

    def _foto_de_agora(self) -> dict[str, Any]:
        """A foto sem leitura nenhuma: a parada, a última, ou a que procura."""
        if self._fase == PARADO:
            return self._foto_parada()
        foto = self._pintada
        if foto is not None and not self._voo.demorando():
            return self._com_a_espera(foto)
        base = foto if foto is not None else {
            "estado": self._fase,
            "portas": None,
            "lugares": list(LUGARES_DA_PORTA),
            "bluetooth_sem_porta": 0,
            "feitas": self._feitas,
            _CHAVE_DA_ULTIMA: self._ultima_gravada(),
        }
        return self._com_a_espera({**base, "porta": None, "procurando": True})

    def _ler_o_storm(self) -> Mapping[str, int] | None:
        return self._storm_dado if self._storm_dado is not None else _storm_do_log()

    def _ler_o_sys(self) -> tuple[Censo, tuple[NoDeEntrada, ...], tuple[Any, ...]]:
        """O barramento, os nós de entrada e os adaptadores — sempre FORA da trava."""
        censo, lidas = self._ler_o_censo(), self._ler_as_entradas()
        try:
            adaptadores = tuple(self._adaptadores())
        except Exception:
            adaptadores = ()
        return censo, lidas, adaptadores

    def _ler_o_censo(self) -> Censo:
        try:
            return self._ler()
        except Exception:
            logger.debug("mapa_das_portas_leitura_falhou", exc_info=True)
            return Censo()

    def _ler_as_entradas(self) -> tuple[NoDeEntrada, ...]:
        try:
            return tuple(self._entradas())
        except Exception:
            logger.debug("mapa_das_portas_nos_falharam", exc_info=True)
            return ()

    def _ultima_gravada(self) -> dict[str, Any] | None:
        return None if self._ultima is None else self._ultima.como_dicionario()

    def _foto_parada(self) -> dict[str, Any]:
        return {
            "estado": PARADO,
            "porta": None,
            "portas": [],
            "lugares": list(LUGARES_DA_PORTA),
            "bluetooth_sem_porta": 0,
            "feitas": self._feitas,
            "calada": False,
            _CHAVE_DA_ULTIMA: self._ultima_gravada(),
        }

    def _foto(
        self, censo: Censo, lidas: Sequence[NoDeEntrada], adaptadores: Sequence[Any]
    ) -> dict[str, Any]:
        """A foto da leitura que já está na mão. Chamada sob a trava: o"""
        mapa = ler_o_mapa(
            maquina=self._carregar(),
            censo=censo,
            entradas=lidas,
            adaptadores=adaptadores,
            storm=self._storm,
            medir_storm=False,
            incluir=(self._da_vez,) if self._da_vez else (),
        )
        da_vez = (
            next((p for p in mapa.portas if set(p.nos) & set(self._da_vez)), None)
            if self._da_vez
            else None
        )
        return {
            "estado": self._fase,
            "porta": None if da_vez is None else da_vez.como_dicionario(),
            "portas": [p.como_dicionario() for p in mapa.portas],
            "lugares": list(mapa.lugares),
            "bluetooth_sem_porta": mapa.bluetooth_sem_porta,
            "feitas": self._feitas,
            _CHAVE_DA_ULTIMA: self._ultima_gravada(),
        }


def _gravar_a_porta(
    porta: PortaDoMapa,
    face: str | None,
    nome: str | None,
    *,
    maquina: MaquinaConfig,
    lidas: Sequence[NoDeEntrada],
    gravar: Callable[[Mapping[str, Any]], Recibo],
    controladores: Mapping[int, str],
    da_vez: bool = False,
    adotar: str | None = None,
) -> Gravacao:
    """A gravação da porta do fluxo único — pelo mesmo compositor do laço.

    A porta SEM número (com o buraco lido, ou o lugar do «Não alcanço») e a
    porta da vez (o DualSense acabou de prová-la) passam pelo
    :func:`_gravar_as_portas` de sempre: o número que o lugar já tem (ou o
    menor livre), a face, o lugar, os nós e o nome, juntos. A porta numerada
    tocada PELA LISTA é revisita pura: a face e o nome, e nada do buraco muda
    — o aparelho que estiver ali agora (um pendrive no lado 3.x) não é quem
    diz onde a entrada está.

    SÓ O NOME, NUMA PORTA SEM NÚMERO (``face`` ``None``), faz a entrada nascer
    com o número e o nome, fora de toda face: o produto não inventa face por
    quem usa. Até 28/09/2026 esse nome ia para ``lugares[L].nome``, um segundo
    registro (A-ENTRADA-TEM-UM-REGISTRO-SO-01).

    NEM NOME NEM FACE (29/09/2026, O-MAPEAR-LISTA-O-QUE-JA-FOI-MAPEADO-01): a
    porta sem número nasce numerada, sem nome e fora de toda face, pelo mesmo
    caminho do «só o nome»; a numerada não tem o que gravar, e a resposta é uma
    ``Gravacao`` que não gravou, sem recusa. Até aqui os dois casos levantavam
    «nada a gravar» antes de olhar a porta, e a frase do Mapear prometia o vazio.
    """
    lidos = {e.no for e in lidas}
    no_sys = bool(porta.lugar and porta.nos and set(porta.nos) & lidos)
    if porta.numero is None and (not porta.lugar or (face is not None and not no_sys)):
        return Gravacao(porta.lugar, "", face or "", False, MOTIVO_SEM_LUGAR)
    if porta.numero is None or (da_vez and no_sys and face is not None):
        caminho = caminho_do_lado_20(porta.nos) or porta.aparelho
        vista = PortaVista(lugar=porta.lugar, caminho=caminho)
        return _gravar_as_portas(
            [(vista, porta.nos)],
            face,
            maquina=maquina,
            gravar=gravar,
            controladores=controladores,
            nome=nome,
            adotar=adotar,
        )
    numero = porta.numero
    if face is None and nome is None:
        return Gravacao(
            porta.lugar, numero, _face_da_entrada(maquina.mapa, numero) or "", False, "",
            (numero,),
        )
    declaracao: dict[str, Any] = {}
    face_final = face or ""
    declarada = maquina.mapa.portas.get(numero)
    if face is None:
        face_final = _face_da_entrada(maquina.mapa, numero) or ""
    elif declarada is None or declarada.filha_de is None:
        faces = [f.model_dump(mode="json") for f in maquina.mapa.faces]
        _por_na_face(faces, face, numero)
        declaracao["mapa"] = {"faces": faces}
    else:
        face_final = _face_da_entrada(maquina.mapa, numero) or face
    if nome is not None:
        declaracao = fundir_declaracao(declaracao, _o_nome_na_posicao(numero, nome))
    if not declaracao:
        return Gravacao(porta.lugar, numero, face_final, True, "", (numero,))
    recibo = _gravar_no_mapa(gravar, declaracao)
    if not recibo.gravou:
        logger.warning("mapa_das_portas_nao_gravou", motivo=recibo.motivo)
    return Gravacao(porta.lugar, numero, face_final, recibo.gravou, recibo.motivo, (numero,))


def _a_sem_resposta_de(maquina: MaquinaConfig, nome: str | None) -> str | None:
    """O número da entrada «sem resposta» que já tem este nome — ``None`` se nenhuma."""
    limpo = " ".join((nome or "").split()).casefold()
    if not limpo:
        return None
    for numero, declarada in sorted(maquina.mapa.portas.items()):
        if declarada.sem_resposta and " ".join((declarada.nome or "").split()).casefold() == limpo:
            return numero
    return None


def _gravar_a_sem_resposta(
    nome: str | None,
    face: str | None,
    *,
    maquina: MaquinaConfig,
    gravar: Callable[[Mapping[str, Any]], Recibo],
) -> Gravacao:
    """A entrada que não respondeu: número, nome e face, e o sinal ``sem_resposta``.

    Sem ``lugar`` e sem ``nos``: o sistema não deu endereço. O mesmo nome já anotado como
    «sem resposta» é a mesma entrada, e a gravação a atualiza.
    """
    limpo = " ".join((nome or "").split())
    numero = _a_sem_resposta_de(maquina, limpo) or _menor_livre(
        set(entradas_do_mapa(maquina.mapa))
    )
    porta: dict[str, Any] = {"sem_resposta": True}
    if limpo:
        porta["nome"] = _o_nome_que_grava(numero, limpo)
    declaracao_do_mapa: dict[str, Any] = {"portas": {numero: porta}}
    face_final = face or _face_da_entrada(maquina.mapa, numero) or ""
    if face is not None:
        faces = [face_.model_dump(mode="json") for face_ in maquina.mapa.faces]
        _por_na_face(faces, face, numero)
        declaracao_do_mapa["faces"] = faces
    recibo = _gravar_no_mapa(gravar, {"mapa": declaracao_do_mapa})
    if not recibo.gravou:
        logger.warning("entrada_sem_resposta_nao_gravou", motivo=recibo.motivo)
    return Gravacao("", numero, face_final, recibo.gravou, recibo.motivo, (numero,))


def _o_nome_que_grava(numero: str, nome: str) -> str | None:
    """O nome que vai para ``portas[numero].nome`` — ``None`` apaga."""
    limpo = " ".join(nome.split())
    if len(limpo) > MAXIMO_DO_NOME_DA_ENTRADA:
        raise ValueError(FRASE_DO_NOME_COMPRIDO)
    return nome_que_vale(numero, limpo)


def _o_nome_na_posicao(numero: str, nome: str) -> dict[str, Any]:
    """A declaração do nome de uma porta NUMERADA — na posição."""
    return {"mapa": {"portas": {numero: {"nome": _o_nome_que_grava(numero, nome)}}}}


def _porta_do_mapa(
    chave: str,
    *,
    numero: str | None,
    nome: str | None,
    rotulo: str | None,
    face: str | None,
    lugar: str,
    caminho: str,
    nos: tuple[str, ...],
    fora: bool,
    medido: Any,
    usb: tuple[str, str] | None = None,
    sem_resposta: bool = False,
) -> PortaDoMapa:
    """``usb`` é ``(velocidade, de onde)`` quando a porta tem declaração — ver"""
    velocidade, de_onde = usb if usb is not None else _usb_da_porta(medido, None, None)
    return PortaDoMapa(
        chave=chave,
        numero=numero,
        nome=nome,
        rotulo=rotulo,
        lugar_no_gabinete=face,
        lugar=lugar,
        caminho=caminho,
        nos=nos,
        fora=fora,
        usb=velocidade,
        usb_de=de_onde,
        controlador=medido.controlador,
        hub=medido.hub,
        hub_produto=medido.hub_produto,
        encaixe=medido.encaixe,
        ocupada=medido.ocupada,
        aparelho=medido.aparelho,
        especie=medido.especie,
        produto=medido.produto,
        e_dualsense=medido.e_dualsense,
        e_bluetooth=medido.e_bluetooth,
        bluetooth=medido.bluetooth,
        storm=medido.storm,
        sem_resposta=sem_resposta,
    )


def _numeros_do_mapa(mapa: MapaDaMesa) -> tuple[str, ...]:
    """Os números do desenho: os das faces, na ordem de produto, e depois o resto."""
    achados: list[str] = []
    for face in mapa.faces:
        for numero in face.portas:
            if numero not in achados:
                achados.append(numero)
                achados.extend(
                    filha
                    for filha, porta in sorted(mapa.portas.items())
                    if porta.filha_de == numero and filha not in achados
                )
    achados.extend(numero for numero in sorted(mapa.portas) if numero not in achados)
    return tuple(achados)


def _furo_da_entrada(
    numero: str,
    maquina: MaquinaConfig,
    buracos: Sequence[Furo],
    controladores: Mapping[int, str],
) -> Furo | None:
    """O buraco de agora que é esta entrada — pelo lugar, ou pelos nós."""
    declarada = maquina.mapa.portas.get(numero)
    if declarada is None:
        return None
    lugar = lugar_da_entrada(maquina, numero)
    if lugar:
        return next((f for f in buracos if _lugar_do_furo(f, controladores) == lugar), None)
    if declarada.nos:
        return next((f for f in buracos if set(f.nos) & set(declarada.nos)), None)
    return None


def _buracos_com_dualsense(
    censo: Censo, lidas: Sequence[NoDeEntrada]
) -> list[tuple[str, ...]]:
    """Os buracos (pelos nós) em que há um DualSense agora, na ordem do ``/sys``."""
    return [
        tuple(furo.nos)
        for furo in furos(lidas)
        if _o_dualsense_no_furo(furo, censo) is not None
    ]


def _storm_do_log() -> dict[str, int] | None:
    """``{caminho do kernel: quantos -71}`` dos últimos 7 dias — ``None`` sem log."""
    try:
        from hefesto_dualsense4unix.integrations import exame_da_mesa

        log = exame_da_mesa.log_do_kernel_watch()
        if log is None:
            return None
        laudo = exame_da_mesa.storm_por_porta(log=log, nomear=exame_da_mesa._sem_nome)
    except Exception:
        logger.debug("mapa_das_portas_storm_falhou", exc_info=True)
        return None
    if laudo.porque_nao:
        return None
    return {porta.porta: porta.quantos for porta in laudo.portas}


def _adaptadores_do_sistema(raiz_bt: str) -> tuple[Any, ...]:
    try:
        from hefesto_dualsense4unix.integrations.mesa_de_radio import (
            adaptadores_bluetooth,
        )

        return tuple(adaptadores_bluetooth(raiz_bt=raiz_bt))
    except Exception:
        return ()


_O_LACO: LacoDaEntrada | None = None
_TRAVA_DO_LACO = threading.Lock()


def o_laco() -> LacoDaEntrada:
    """O laço do processo — um só, como o rascunho do mapa da aba 08."""
    global _O_LACO
    with _TRAVA_DO_LACO:
        if _O_LACO is None:
            _O_LACO = LacoDaEntrada()
        return _O_LACO


_O_MAPA: MapearAsPortas | None = None


def o_mapa() -> MapearAsPortas:
    """O fluxo único do processo — um só, como o laço (A-08-UM-MAPEAR-SO-01)."""
    global _O_MAPA
    with _TRAVA_DO_LACO:
        if _O_MAPA is None:
            _O_MAPA = MapearAsPortas()
        return _O_MAPA


def _controladores(censo: Censo) -> dict[int, str]:
    """``{busnum: controlador PCI}`` pelos hubs-raiz do censo que já está na mão."""
    from hefesto_dualsense4unix.integrations.mapa_das_portas import controladores_do_censo

    return controladores_do_censo(censo)


def _nao_sei(censo: Censo) -> bool:
    """A leitura do barramento não respondeu? Sem hub-raiz nenhum, é "não sei"."""
    return not any(aparelho.e_raiz for aparelho in censo.aparelhos)


def _entrada_do_caminho(
    maquina: MaquinaConfig,
    caminho: str,
    controladores: Mapping[int, str] | None = None,
    *,
    sem_lugar: bool = False,
) -> str | None:
    """O número da entrada em que um aparelho com este caminho está — ``None`` se nenhuma."""
    if not caminho:
        return None
    for numero, porta in sorted(maquina.mapa.portas.items()):
        if sem_lugar and porta.lugar:
            continue
        if caminho in caminhos_da_porta(porta, controladores):
            return numero
    return None


def _menor_livre(usados: set[str]) -> str:
    """O menor inteiro que ainda não é entrada do desenho."""
    ocupados = {int(n) for n in usados if n.isdigit()}
    proximo = 1
    while proximo in ocupados:
        proximo += 1
    return str(proximo)


def _ler_o_barramento() -> Censo:
    from hefesto_dualsense4unix.integrations.censo_do_barramento import (
        ler_o_barramento,
    )

    return ler_o_barramento()


def _listar_as_entradas() -> tuple[NoDeEntrada, ...]:
    from hefesto_dualsense4unix.integrations.entradas_do_gabinete import (
        listar_entradas,
    )

    return listar_entradas()


def _controladores_do_sistema() -> dict[int, str]:
    from hefesto_dualsense4unix.integrations.mesa_de_radio import (
        controladores_dos_barramentos,
    )

    return controladores_dos_barramentos()


__all__ = [
    "EM_PE",
    "ESPERANDO",
    "FACES",
    "FACE_ATRAS",
    "FACE_DO_HUB_DECLARADO",
    "FACE_EM_PE",
    "FACE_ESCRIVANINHA",
    "FACE_FRENTE",
    "FACE_HUB",
    "FACE_QUE_E_ALTO",
    "FACE_QUE_E_PERTO",
    "FIM",
    "FOLEGO_DA_LEITURA_S",
    "LETRA_DA_PONTA",
    "LIGACOES_DECLARAVEIS",
    "LUGARES_DA_PORTA",
    "LUGAR_FRENTE",
    "LUGAR_HUB",
    "LUGAR_LATERAL",
    "LUGAR_MONITOR",
    "LUGAR_OUTRO",
    "LUGAR_TOPO",
    "LUGAR_TRASEIRA",
    "NA_PORTA",
    "PALAVRA_DA_ENTRADA",
    "PARADO",
    "RECUSA_A_ENTRADA_OCUPADA",
    "RECUSA_A_MESMA_ENTRADA",
    "RECUSA_FORA_DO_MAPA",
    "RECUSA_LIGACOES_DEMAIS",
    "RECUSA_NENHUMA_MAPEADA",
    "RECUSA_O_APARELHO_JA_TEM_ENTRADA",
    "RECUSA_O_APARELHO_SAIU",
    "SENTADA",
    "TELAS",
    "TIPOS_DECLARAVEIS_DO_APARELHO",
    "VELOCIDADES_DECLARAVEIS",
    "Gravacao",
    "LacoDaEntrada",
    "MapaDasPortas",
    "MapearAsPortas",
    "NomeDado",
    "Pendencia",
    "Pergunta",
    "PortaDoMapa",
    "PortaVista",
    "dar_nome_a_entrada",
    "dar_nome_ao_adaptador",
    "de_quem_pende",
    "declarar_a_ligacao",
    "declarar_a_velocidade",
    "declarar_o_aparelho",
    "declarar_o_extensor",
    "declarar_o_lugar_da_entrada",
    "ensinar_a_entrada",
    "face_do_lugar",
    "faces_dos_hubs",
    "ler_o_mapa",
    "nome_da_entrada",
    "nome_da_porta",
    "nome_do_lugar",
    "o_laco",
    "o_mapa",
    "ponta_do_extensor",
    "rotulo_da_entrada",
    "rotulo_do_numero",
    "rotulos_das_entradas",
    "trocar_as_entradas",
    "voltar_ao_automatico",
]
