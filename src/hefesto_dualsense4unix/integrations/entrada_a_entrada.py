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
    VELOCIDADE_SUPERSPEED_MBPS,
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
    ID_DO_LUGAR_DE_FABRICA,
    LUGARES_DE_FABRICA,
    TIPOS_DE_RADIO,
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


FACE_FRENTE = LUGARES_DE_FABRICA["frente"]
FACE_ATRAS = LUGARES_DE_FABRICA["atras"]
FACE_HUB = LUGARES_DE_FABRICA["hub"]
FACE_ESCRIVANINHA = LUGARES_DE_FABRICA["escrivaninha"]
FACES = (FACE_FRENTE, FACE_ATRAS, FACE_HUB, FACE_ESCRIVANINHA)

LUGAR_FRENTE = FACE_FRENTE
LUGAR_TRASEIRA = FACE_ATRAS
LUGAR_TOPO = LUGARES_DE_FABRICA["topo"]
LUGAR_LATERAL = LUGARES_DE_FABRICA["lateral"]
LUGAR_HUB = FACE_HUB
LUGAR_MONITOR = LUGARES_DE_FABRICA["monitor"]
LUGAR_OUTRO = LUGARES_DE_FABRICA["outro"]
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


def identificador_do_lugar(nome: str) -> str:
    return ID_DO_LUGAR_DE_FABRICA[nome]


def lugar_do_identificador(identificador: str, entre: Sequence[str]) -> str:
    nome = LUGARES_DE_FABRICA.get(identificador)
    if nome is None or nome not in entre:
        raise ValueError(f"{identificador!r} não é um lugar do gabinete que o produto conhece")
    return nome

LIGACOES_DECLARAVEIS = ("hub",)
TIPOS_DECLARAVEIS_DO_APARELHO = tuple(tipo for tipo, _rotulo in TIPOS_DE_RADIO)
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
    lugar: str
    nome: str | None
    gravou: bool
    motivo: str = ""


@dataclass(frozen=True)
class _Vaga:
    furo: Furo
    lugar: str
    de_fora: bool


class LacoDaEntrada:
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
        with self._trava:
            sessao = self._sessao
        censo, lidas = self._ler_o_censo(), self._ler_as_entradas()
        with self._trava:
            if self._sessao != sessao:
                return self._pintar()
            self._zerar(SENTADA)
            self._primeiro = lugar or None
            self._andar_sentada(censo, lidas)
            return self._pintar()

    def olhar(self) -> dict[str, Any]:
        with self._trava:
            fase, sessao = self._fase, self._sessao
            if fase not in (SENTADA, EM_PE):
                return self._pintar()
        censo, lidas = self._ler_o_censo(), self._ler_as_entradas()
        with self._trava:
            if self._sessao == sessao and self._fase == fase and not _nao_sei(censo):
                if fase == SENTADA:
                    self._andar_sentada(censo, lidas)
                elif lidas:
                    self._andar_em_pe(censo, lidas)
            return self._pintar()

    def foto_sem_esperar(self) -> dict[str, Any]:
        if self._fase in (SENTADA, EM_PE):
            self._voo.disparar()
        return self._pintada

    def responder(self, face: str) -> Gravacao:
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
                    self._andar_sentada(censo, lidas)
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
        with self._trava:
            self._zerar(PARADO)
            self._pintar()

    def estado(self) -> dict[str, Any]:
        with self._trava:
            return self._foto()


    def _andar_sentada(self, censo: Censo, lidas: Sequence[NoDeEntrada]) -> None:
        perguntas = _perguntas_sentadas(
            censo,
            self._carregar(),
            _controladores(censo),
            lidas,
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
            porta = _porta_vista(dualsense, maquina, controladores, furo)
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
            "ultima": ultima,
        }


def _perguntas_sentadas(
    censo: Censo,
    maquina: MaquinaConfig,
    controladores: Mapping[int, str],
    lidas: Sequence[NoDeEntrada] = (),
    *,
    ja_perguntados: set[str],
) -> tuple[Pergunta, ...]:
    grupos: dict[str, list[Aparelho]] = {}
    buracos: dict[str, Furo | None] = {}
    do_aparelho = {e.aparelho: furo for furo in furos(lidas) for e in furo.entradas if e.aparelho}
    for aparelho in censo.conectados():
        if not (aparelho.nome_do_kernel and aparelho.devpath and aparelho.controlador_pci):
            continue
        furo = do_aparelho.get(aparelho.nome_do_kernel)
        lugar = _lugar_do_aparelho(aparelho, furo, controladores)
        grupos.setdefault(lugar, []).append(aparelho)
        buracos.setdefault(lugar, furo)

    sem_lugar: dict[str, tuple[PortaVista, list[Aparelho]]] = {}
    for lugar, membros in grupos.items():
        if lugar in ja_perguntados:
            continue
        porta = _porta_vista(
            _o_lado_20(membros),
            maquina,
            controladores,
            buracos[lugar],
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
    return min(membros, key=lambda a: (a.velocidade_mbps, a.busnum))


def _o_dualsense_no_furo(furo: Furo, censo: Censo) -> Aparelho | None:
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
    rapidos = {e.no for e in furo.entradas if e.velocidade_mbps >= VELOCIDADE_SUPERSPEED_MBPS}
    nos = sorted(
        (no for no in furo.nos if caminho_do_no(no)),
        key=lambda no: (no in rapidos, int(caminho_do_no(no).partition("-")[0])),
    )
    return lugar_do_no(nos[0], controladores) if nos else ""


def _lugares_do_furo(furo: Furo, controladores: Mapping[int, str]) -> set[str]:
    return {lugar_do_no(no, controladores) for no in furo.nos} - {""}


def _o_furo_e_conhecido(
    furo: Furo, maquina: MaquinaConfig, controladores: Mapping[int, str]
) -> bool:
    lugar = _lugar_do_furo(furo, controladores)
    if lugar and _numero_conhecido(maquina, lugar, "", controladores, furo.nos) is not None:
        return True
    nos, lugares = set(furo.nos), _lugares_do_furo(furo, controladores)
    return any(
        nos & set(porta.nos) and (not porta.lugar or porta.lugar in lugares)
        for porta in maquina.mapa.portas.values()
    )


def _nos_do_aparelho(caminho: str, lidas: Sequence[NoDeEntrada]) -> tuple[str, ...]:
    furo = entrada_de(caminho, lidas, real=_sem_link)
    return () if furo is None else tuple(furo.nos)


def _sem_link(_caminho: str) -> str:
    return ""


def _lugar_do_aparelho(
    aparelho: Aparelho, furo: Furo | None, controladores: Mapping[int, str]
) -> str:
    do_furo = _lugar_do_furo(furo, controladores) if furo is not None else ""
    return do_furo or lugar_de(aparelho.controlador_pci, aparelho.devpath)


def _porta_vista(
    aparelho: Aparelho,
    maquina: MaquinaConfig,
    controladores: Mapping[int, str],
    furo: Furo | None = None,
    *,
    e_hub: bool | None = None,
) -> PortaVista:
    lugar = _lugar_do_aparelho(aparelho, furo, controladores)
    entrada = _numero_conhecido(
        maquina, lugar, aparelho.nome_do_kernel, controladores,
        () if furo is None else furo.nos,
    )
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
    nos: Sequence[str] = (),
) -> str | None:
    do_caminho = _entrada_do_caminho(maquina, caminho, controladores)
    if do_caminho is not None and maquina.mapa.portas[do_caminho].lugar:
        return do_caminho
    numero = entrada_do_lugar(maquina, lugar)
    if numero is not None and not _e_de_outro_furo(
        maquina.mapa.portas[numero], lugar, nos, controladores
    ):
        return numero
    do_furo = [caminho_do_no(no) for no in nos] or caminhos_do_lugar(lugar, controladores)
    caminhos = {caminho, *do_furo} - {""}
    achados = {
        achado
        for um in caminhos
        if (achado := _entrada_do_caminho(maquina, um, controladores, sem_lugar=True))
        is not None
    }
    return achados.pop() if len(achados) == 1 else None


def _e_de_outro_furo(
    porta: PortaDeclarada,
    lugar: str,
    nos: Sequence[str],
    controladores: Mapping[int, str],
) -> bool:
    if not nos or set(porta.nos) & set(nos):
        return False
    return any(lugar_do_no(no, controladores) == lugar for no in porta.nos)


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
        numero = _numero_conhecido(maquina, porta.lugar, porta.caminho, controladores, nos)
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
            if vizinha.lugar == porta.lugar and _e_de_outro_furo(
                vizinha, porta.lugar, nos, controladores
            ):
                declaracao_das_portas[outro] = {"lugar": None}
            elif vizinha.lugar == porta.lugar or (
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
    if face in FACES or face in LUGARES_DA_PORTA:
        return True
    if face in faces_dos_hubs(maquina.mapa).values():
        return True
    return any(existente.nome == face for existente in maquina.mapa.faces)


def _gravar_no_mapa(
    gravar: Callable[[Mapping[str, Any]], Recibo],
    declaracao: Mapping[str, Any],
) -> Recibo:
    return gravar(declaracao)


def _por_na_face(faces: list[dict[str, Any]], face: str, numero: str) -> None:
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
    numero = _numero_conhecido(
        documento, lugar_do_caminho(chave, barramentos), chave, barramentos
    ) or _entrada_do_caminho(documento, chave, barramentos)
    if numero is not None:
        return rotulo_do_numero(numero, maquina=documento)
    if so_o_declarado or not FORMA_DO_CAMINHO.match(chave):
        return None
    busnum, _, devpath = chave.partition("-")
    return _rotulo_de_reserva(barramentos.get(int(busnum), ""), devpath, barramentos)


def nome_da_entrada(numero: str, *, maquina: MaquinaConfig) -> str | None:
    declarada = maquina.mapa.portas.get(numero)
    return nome_que_vale(numero, declarada.nome if declarada is not None else None)


def rotulo_do_numero(numero: str, *, maquina: MaquinaConfig | None = None) -> str | None:
    if not numero:
        return None
    nome = nome_da_entrada(numero, maquina=maquina) if maquina is not None else None
    return _rotulo(numero, nome)


def rotulos_das_entradas(maquina: MaquinaConfig) -> dict[str, dict[str, str]]:
    saida: dict[str, dict[str, str]] = {}
    for numero in _numeros_do_mapa(maquina.mapa):
        nome = nome_da_entrada(numero, maquina=maquina)
        saida[numero] = {"rotulo": _rotulo(numero, nome), "naFrase": _na_frase(numero, nome)}
    return saida


def _rotulo_de_reserva(
    controlador: str, devpath: str, controladores: Mapping[int, str]
) -> str | None:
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
    caminho: str = "",
    maquina: MaquinaConfig | None = None,
    controladores: Mapping[int, str] | None = None,
) -> str | None:
    partes = partes_do_lugar(lugar)
    if partes is None:
        return None
    documento = maquina if maquina is not None else carregar_maquina()
    barramentos = controladores if controladores is not None else _controladores_do_sistema()
    numero = _numero_conhecido(documento, lugar, caminho, barramentos)
    if numero is not None:
        return rotulo_do_numero(numero, maquina=documento)
    return _rotulo_de_reserva(partes[0], partes[1], barramentos)


def dar_nome_ao_adaptador(
    endereco: str,
    nome: str,
    *,
    gravar: Callable[[Mapping[str, Any]], Recibo] = declarar_a_maquina,
) -> NomeDado:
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
    if porta is None:
        return {"lugar": None, "nos": [], "liga": None, "extensor": None, "usb": None}
    return {"lugar": porta.lugar, "nos": list(porta.nos), "liga": porta.liga,
            "extensor": porta.extensor, "usb": porta.usb}


def _a_ponta_de(mapa: MapaDaMesa, ponta: str, numero: str) -> PortaDeclarada | None:
    vizinha = mapa.portas.get(ponta)
    return vizinha if vizinha is not None and vizinha.filha_de == numero else None


def _a_ponta_inteira(ponta: PortaDeclarada | None, filha_de: str) -> dict[str, Any]:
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
    vale = _o_nome_que_grava(numero, nome or "")
    return _declarar_na_entrada(numero, {"nome": vale}, maquina=maquina, gravar=gravar)


def _declarar_na_entrada(
    numero: str,
    campos: Mapping[str, Any],
    *,
    maquina: MaquinaConfig | None,
    gravar: Callable[[Mapping[str, Any]], Recibo],
) -> Recibo:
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
    return f"{numero}{LETRA_DA_PONTA}" if _SO_DIGITOS.match(numero) else None


def _mae_da_ponta(mapa: MapaDaMesa, numero: str) -> str | None:
    for mae in entradas_do_mapa(mapa):
        porta = mapa.portas.get(mae)
        if porta is not None and porta.extensor and ponta_do_extensor(mae) == numero:
            return mae
    return None


@dataclass(frozen=True)
class Pendencia:
    entrada: str
    lida: str | None = None
    declarada: bool = False
    barramento: str | None = None


def de_quem_pende(mapa: MapaDaMesa) -> dict[str, Pendencia]:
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
    return {
        numero: FACE_DO_HUB_DECLARADO.format(numero=numero)
        for numero in _numeros_do_mapa(mapa)
        if (porta := mapa.portas.get(numero)) is not None and porta.liga == "hub"
    }


def _usb_da_porta(
    medido: Any, declarada: int | None, censo: Censo | None, nos: Sequence[str] = ()
) -> tuple[str, str]:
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

_CHAVE_DA_ULTIMA = "ultima"

RAIZ_BT_PADRAO = "/sys/class/bluetooth"


@dataclass(frozen=True)
class PortaDoMapa:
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
    portas: tuple[PortaDoMapa, ...] = ()
    bluetooth_sem_porta: int = 0
    lugares: tuple[str, ...] = LUGARES_DA_PORTA

    def porta(self, chave: str) -> PortaDoMapa | None:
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

    listados = {p.lugar for p in portas if p.lugar} | {
        _lugar_do_furo(f, controladores) for f in buracos if tuple(f.nos) in vistos}
    for lugar in documento.mapa.fora:
        if lugar in listados:
            continue
        furo_do_lugar = next(
            (
                f
                for f in buracos
                if _lugar_do_furo(f, controladores) == lugar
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
        self.abrir()
        return self.olhar()

    def olhar(self) -> dict[str, Any]:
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
        with self._trava:
            self._fase = PARADO
            self._da_vez = ()
            self._antes = frozenset()
            self._primeira = False
            self._sessao += 1
            self._pintada = None

    def estado(self) -> dict[str, Any]:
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
        if self._fase == PARADO:
            return self._foto_parada()
        self._voo.disparar()
        return self._foto_de_agora()

    def esperar_de_novo(self) -> None:
        with self._trava:
            self._esperar_de_novo()

    def anotar_sem_resposta(
        self, *, nome: str | None = None, lugar: str | None = None
    ) -> Gravacao:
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
        if self._fase == PARADO:
            return
        self._fase = ESPERANDO
        self._da_vez = ()
        self._espera_desde = self._relogio()
        if self._pintada is not None:
            self._pintada = {**self._pintada, "estado": ESPERANDO, "porta": None}

    def _calada_agora(self) -> bool:
        desde = self._espera_desde
        return (
            self._fase == ESPERANDO
            and desde is not None
            and self._relogio() - desde >= ESPERA_SEM_CONTROLE_S
        )

    def _com_a_espera(self, foto: dict[str, Any]) -> dict[str, Any]:
        return {**foto, "calada": self._calada_agora()}

    def _foto_de_agora(self) -> dict[str, Any]:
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
    limpo = " ".join(nome.split())
    if len(limpo) > MAXIMO_DO_NOME_DA_ENTRADA:
        raise ValueError(FRASE_DO_NOME_COMPRIDO)
    return nome_que_vale(numero, limpo)


def _o_nome_na_posicao(numero: str, nome: str) -> dict[str, Any]:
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
    declarada = maquina.mapa.portas.get(numero)
    if declarada is None:
        return None
    lugar = lugar_da_entrada(maquina, numero)
    if lugar:
        return min(
            (f for f in buracos if lugar in _lugares_do_furo(f, controladores)
             and entrada_do_lugar(maquina, _lugar_do_furo(f, controladores)) in (None, numero)),
            key=lambda f: (
                not set(f.nos) & set(declarada.nos),
                _lugar_do_furo(f, controladores) != lugar,
            ),
            default=None,
        )
    if declarada.nos:
        return next((f for f in buracos if set(f.nos) & set(declarada.nos)), None)
    return None


def _buracos_com_dualsense(
    censo: Censo, lidas: Sequence[NoDeEntrada]
) -> list[tuple[str, ...]]:
    return [
        tuple(furo.nos)
        for furo in furos(lidas)
        if _o_dualsense_no_furo(furo, censo) is not None
    ]


def _storm_do_log() -> dict[str, int] | None:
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
    global _O_LACO
    with _TRAVA_DO_LACO:
        if _O_LACO is None:
            _O_LACO = LacoDaEntrada()
        return _O_LACO


_O_MAPA: MapearAsPortas | None = None


def o_mapa() -> MapearAsPortas:
    global _O_MAPA
    with _TRAVA_DO_LACO:
        if _O_MAPA is None:
            _O_MAPA = MapearAsPortas()
        return _O_MAPA


def _controladores(censo: Censo) -> dict[int, str]:
    from hefesto_dualsense4unix.integrations.mapa_das_portas import controladores_do_censo

    return controladores_do_censo(censo)


def _nao_sei(censo: Censo) -> bool:
    return not any(aparelho.e_raiz for aparelho in censo.aparelhos)


def _entrada_do_caminho(
    maquina: MaquinaConfig,
    caminho: str,
    controladores: Mapping[int, str] | None = None,
    *,
    sem_lugar: bool = False,
) -> str | None:
    if not caminho:
        return None
    return min(
        (numero for numero, porta in sorted(maquina.mapa.portas.items())
         if not (sem_lugar and porta.lugar) and caminho in caminhos_da_porta(porta, controladores)),
        key=lambda n: caminho_da_porta(maquina.mapa.portas[n], controladores) != caminho,
        default=None,
    )


def _menor_livre(usados: set[str]) -> str:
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
    "faces_dos_hubs",
    "identificador_do_lugar",
    "ler_o_mapa",
    "lugar_do_identificador",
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
