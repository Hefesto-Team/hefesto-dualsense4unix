"""O ``hefesto-mod.json``: o contrato de uma modificação, lido por pydantic.

Em JSON, e não em TOML, porque o produto aceita Python 3.10 (``pyproject.toml``,
``requires-python``) e o ``tomllib`` só existe a partir do 3.11. Campo que o
esquema não conhece é recusado (``extra="forbid"``): um erro de digitação numa
permissão nunca vira permissão a menos nem a mais.

Toda recusa sai como :class:`ManifestoRecusadoError`, com UMA frase para a tela.
"""
from __future__ import annotations

import contextlib
import json
import math
import re
import unicodedata
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    ValidationInfo,
    field_validator,
    model_validator,
)

from hefesto_dualsense4unix.core.events import EventTopic
from hefesto_dualsense4unix.integrations.exame_da_mesa import VIDS_DE_CONTROLE
from hefesto_dualsense4unix.mods import API_DAS_MODIFICACOES
from hefesto_dualsense4unix.mods.tema import conferir_o_bloco_e_as_opcoes
from hefesto_dualsense4unix.utils.maquina import _CHAVE_DE_LANCADOR


def _texto_de_uma_linha(valor: str) -> str:
    """O texto da tela e do terminal: sem caractere C do Unicode nem separador de linha."""
    for letra in valor:
        if unicodedata.category(letra)[0] == "C" or letra in "\u2028\u2029":
            raise ValueError(f"o texto tem um caractere de controle (U+{ord(letra):04X})")
    return valor


Texto = Annotated[str, AfterValidator(_texto_de_uma_linha)]

NOME_DO_MANIFESTO = "hefesto-mod.json"
PASTA_DE_FABRICA = Path(__file__).resolve().parent / "de_fabrica"


def ids_de_fabrica() -> frozenset[str]:
    """Os ids das extensões que vêm no pacote (uma pasta com manifesto em ``de_fabrica/``)."""
    try:
        return frozenset(p.name for p in PASTA_DE_FABRICA.iterdir()
                         if (p / NOME_DO_MANIFESTO).is_file())
    except OSError:
        return frozenset()

TIPOS = ("processo", "lancador", "tema")

NOME_DAS_ENTRADAS = "controle.entradas"
NOME_DO_MOVIMENTO = "controle.movimento"
NOME_DA_LUZ = "controle.luz"

TOPICOS_DE_LEITURA: dict[str, tuple[str, ...]] = {
    "estado": (EventTopic.STATE_UPDATE,),
    "botoes": (EventTopic.BUTTON_DOWN, EventTopic.BUTTON_UP),
    "entradas": (NOME_DAS_ENTRADAS,),
    "movimento": (NOME_DO_MOVIMENTO,),
    "luz": (NOME_DA_LUZ,),
    "bateria": (EventTopic.BATTERY_CHANGE,),
    "conexao": (  # (noqa-acento)
        EventTopic.CONTROLLER_CONNECTED,
        EventTopic.CONTROLLER_DISCONNECTED,
    ),
    "jogo.vibracao": (
        EventTopic.JOGO_VIBRACAO,
        EventTopic.JOGO_FECHOU,
    ),
    "jogo.gatilho": (EventTopic.JOGO_GATILHO,),
    "jogo.haptica": (EventTopic.JOGO_HAPTICA,),
    "perfil.jogo": (EventTopic.PERFIL_TROCOU,),
    "jogo.acessorio": (EventTopic.JOGO_ACESSORIO,),
    "acessorios.gesto": (EventTopic.ACESSORIOS_GESTO,),
    "jogo.som": (EventTopic.JOGO_SOM,),
    "microfone.nivel": (EventTopic.MICROFONE_NIVEL,),
    "jogo.identidade": (EventTopic.JOGO_IDENTIDADE,),
    "modo.aba": (EventTopic.MODO_ABA,),
    "jogo.memoria": ("jogo.memoria",),
    "jogo.tela": ("jogo.tela",),
    "jogo.estilo": ("jogo.estilo",),
    "sistema.som": ("sistema.som",),
}

TOPICOS_DE_PUBLICACAO: dict[str, str] = {
    "jogo.acessorio": EventTopic.JOGO_ACESSORIO,
}

NOME_DA_FUNCAO = re.compile(r"^[a-z][a-z0-9_]{0,31}\Z")
FUNCOES_POR_PEDIDO = 16

CANAIS_DE_ESCRITA = ("luz", "vibracao", "gatilho")

ALCANCES_DE_REDE = ("nenhuma", "maquina", "local", "internet")

PERMISSOES_SIMPLES = ("bluetooth", "lancador", "tema", "aparelhos", "jogos")

_O_QUE_DEIXA: dict[str, str] = {
    "ler:estado": "Ler os botões, os eixos, os gatilhos e a bateria do controle do jogador 1.",
    "ler:botoes": "Saber quando um botão é apertado e solto.",
    "ler:entradas": "Ler os analógicos, os gatilhos e o touchpad de cada controle.",
    "ler:movimento": "Ler o giroscópio e o acelerômetro de cada controle.",
    "ler:luz": "Saber a cor que a barra de luz de cada controle mostra agora.",
    "ler:bateria": "Saber a carga da bateria.",
    "ler:conexao": "Saber quando um controle entra ou sai.",  # (noqa-acento)
    "ler:jogo.vibracao": (
        "Saber a vibração que o jogo pede a cada controle e quando o jogo fecha."
    ),
    "ler:jogo.gatilho": (
        "Saber o efeito de gatilho que o jogo pede a cada controle."
    ),
    "ler:jogo.haptica": (
        "Saber a intensidade da vibração fina que o jogo envia a cada controle."
    ),
    "ler:perfil.jogo": "Saber o perfil, o jogo e o estilo em uso em cada controle.",
    "ler:jogo.acessorio": (
        "Receber o que o jogo pede a um acessório, passado por outra extensão."
    ),
    "publicar:jogo.acessorio": (
        "Passar a outras extensões o que o jogo pede a um acessório."
    ),
    "ler:acessorios.gesto": (
        "Receber os gestos do botão PS que comandam os acessórios, sem receber botão nenhum."
    ),
    "publicar:acessorios.estado": (
        "Mostrar na janela da extensão o que a extensão faz agora e, se houver, as conexões e os "
        "aparelhos, que aparecem também na aba Conexões."
    ),
    "pedir:luz.pulso": (
        "Pedir que a barra de luz de um controle pulse na cor escolhida, nos perfis do estilo "
        "que a extensão traz."
    ),
    "ler:jogo.som": (
        "Saber quando o som do jogo estala, de que lado e com que timbre, sem receber o áudio."
    ),
    "ler:microfone.nivel": (
        "Saber o volume do microfone de cada controle e se o jogo o escuta, sem receber a voz."
    ),
    "ler:jogo.identidade": "Saber qual jogo está aberto, a versão dele e a loja de onde veio.",
    "ler:jogo.memoria": (
        "Ler do jogo só os valores que a receita declara, como a vida, com a chave «Memória» "
        "daquele jogo ligada."
    ),
    "ler:jogo.tela": (
        "Saber do dano, do clarão, do escuro e do tremor na tela do jogo, em números, sem "
        "receber a imagem, só depois do clique em «Ver a tela»."
    ),
    "ler:modo.aba": (
        "Saber em que seções de cada controle o modo que a extensão traz está aceso."
    ),
    "ler:jogo.estilo": "Saber o estilo do jogo aberto, como Terror, FPS ou Corrida.",
    "ler:sistema.som": (
        "Saber o volume do som que toca no computador, sem receber o áudio."
    ),
    "pedir:lancador.abrir": "Abrir um jogo que a própria extensão lista, pelo Hefesto.",
    "pedir:acessivel": (  # (noqa-acento)
        "Mover o cursor, clicar e apertar teclas no computador pelos botões do controle, e "
        "deixar o controle parado para o jogo, só enquanto a extensão pede."
    ),
    "escrever:luz": "Mudar a cor da luz de um controle.",
    "escrever:vibracao": "Fazer um controle vibrar e deixar a vibração dele mais fraca.",
    "escrever:gatilho": "Mudar a resistência dos gatilhos de um controle.",
    "escrever:haptica": "Tocar na vibração fina de um controle os padrões que a extensão traz.",
    "escrever:som": (
        "Tocar no alto-falante de um controle um som curto, ou o estalo que o jogo acabou de fazer."
    ),
    "escrever:leds": "Acender por um instante as cinco luzes de jogador de um controle.",
    "escrever:corpo": (
        "Ligar num controle o som do jogo na vibração e a vibração ao apertar o L2 e o R2, só "
        "enquanto a extensão pede."
    ),
    "escrever:alto_falante": (
        "Escolher num controle se o alto-falante toca só o som do jogo ou o som inteiro do "
        "computador, e o volume dele, só enquanto a extensão pede."
    ),
    "escrever:mira": (
        "Deixar a mira do giroscópio mais pesada por alguns segundos, e desligar o giroscópio de "
        "um controle enquanto a extensão está ligada."
    ),
    "rede:nenhuma": "Sem acesso à rede.",
    "rede:maquina": "Falar só com programas desta máquina.",
    "rede:local": "Usar a rede desta casa.",
    "rede:internet": "Usar a internet.",
    "bluetooth": "Falar com aparelhos por Bluetooth.",
    "lancador": "Acrescentar um lançador de jogos e abrir os jogos que ele lista.",
    "tema": "Trocar as cores da interface e o lado dos botões da janela.",
    "aparelhos": "Abrir aparelhos ligados ao computador.",
    "jogos": "Ler as pastas dos jogos instalados na Steam, sem mudar nada.",
}

BOTOES_DO_POR_BOTAO = (
    "cross", "circle", "square", "triangle", "l1", "r1", "l2", "r2", "l3", "r3",
    "dpad_up", "dpad_down", "dpad_left", "dpad_right", "options", "create",
    "touchpad_left_press", "touchpad_middle_press", "touchpad_right_press",
)
PASSOS_DA_FORMA = 16
SEGUNDOS_DO_PASSO = 10.0
FORMAS_POR_OPCAO = 16
FRASE_DA_ABA_DESLIGADA = 30
ACOES_DA_JANELA = 8
ACOES_DO_APARELHO = 6
ACAO_DE_LIGAR = "ligar"
ICONES_DA_ACAO = ("procurar", "testar", "esquecer", "ligar", "atualizar")
MODOS_DO_LIVRE = ("soltar", "segurar", "repetir")


def forma_valida(nome: object, passos: object) -> bool:
    """A forma ``nome: [[força 0..1, segundos], ...]``: o nome de 1 a 20 letras, até 16 passos,
    cada passo até 10 s. A régua é uma só, do ``por_botao`` e do ``livre``."""
    if not isinstance(nome, str) or not 1 <= len(nome) <= 20:
        return False
    if not isinstance(passos, list) or len(passos) > PASSOS_DA_FORMA:
        return False
    for passo in passos:
        if not (isinstance(passo, (list, tuple)) and len(passo) == 2
                and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in passo)):
            return False
        if not (0.0 <= passo[0] <= 1.0 and 0.0 < passo[1] <= SEGUNDOS_DO_PASSO):
            return False
    return True

COR_HEXA = re.compile(r"^#[0-9a-fA-F]{6}\Z")

PERMISSOES_DO_ESTADO = ("ler:acessorios.gesto", "publicar:acessorios.estado")
PRESENTE_NO_ESTADO = "@presente"
TOPICO_DA_MEMORIA_DO_JOGO = "jogo.memoria"

_NOME_DE_HOST = re.compile(r"^(?=.{1,253}\Z)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
                           r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*\Z")


def endereco_valido(texto: str) -> tuple[str, int] | None:
    """``host:porta`` de uma opção ``endereco``: ``(host, porta)``, ou ``None`` fora da forma.

    O host é um IPv4, um nome (``meu-pc.local``) ou um IPv6 entre colchetes; a porta, de 1 a 65535.
    """
    import ipaddress

    host, separador, porta = texto.strip().rpartition(":")
    if not separador or not (porta.isascii() and porta.isdigit()) or not 1 <= int(porta) <= 65535:
        return None
    colchetes = host.startswith("[") and host.endswith("]")
    if colchetes or host.replace(".", "").isdigit():
        try:
            ip: ipaddress.IPv4Address | ipaddress.IPv6Address | None = ipaddress.ip_address(
                host[1:-1] if colchetes else host)
        except ValueError:
            ip = None
        valido = ip is not None and ip.version == (6 if colchetes else 4)
        return (host, int(porta)) if valido else None
    return (host, int(porta)) if _NOME_DE_HOST.match(host) else None


CHAVE_DE_JOGO = re.compile(r"^steam_app_[0-9]{1,12}\Z")

_SPDX = re.compile(r"^[A-Za-z0-9.+-]+(?: (?:AND|OR|WITH) [A-Za-z0-9.+-]+)*\Z")
_CLAUSULA_DA_FAIXA = re.compile(r"^(>=|<=|==|>|<)?\s*([0-9]{1,6})\Z")


class ManifestoRecusadoError(ValueError):
    """O manifesto não serve; ``frase`` é o que a tela mostra, ``pedido`` o que falta."""

    def __init__(self, frase: str, versao: str = "", pedido: str = "") -> None:
        super().__init__(frase)
        self.frase = frase
        self.versao = versao
        self.pedido = pedido


class PaginaQueFaltaError(ManifestoRecusadoError):
    """O arquivo da página declarada não está na pasta: recusa só a página, nunca a extensão."""


def _clausulas(faixa: str) -> list[tuple[str, int]]:
    """``">=1,<3"`` vira ``[(">=", 1), ("<", 3)]``; número solto vale ``==``."""
    saida: list[tuple[str, int]] = []
    for pedaco in faixa.split(","):
        casou = _CLAUSULA_DA_FAIXA.match(pedaco.strip())
        if casou is None:
            raise ValueError(f"faixa de api ilegível: {faixa!r}")
        saida.append((casou.group(1) or "==", int(casou.group(2))))
    return saida


def aceita_a_api(faixa: str, versao: int = API_DAS_MODIFICACOES) -> bool:
    """A faixa declarada aceita esta versão da porta?"""
    contas = {
        ">=": versao.__ge__, "<=": versao.__le__, "==": versao.__eq__,
        ">": versao.__gt__, "<": versao.__lt__,
    }
    return all(contas[op](numero) for op, numero in _clausulas(faixa))


_VERSAO_DO_HEFESTO = re.compile(r"^\d{1,4}(?:\.\d{1,4}){0,3}\Z")
NOME_DA_EXTENSAO_SEM_NOME = "A extensão"


def _numeros_da_versao(texto: str) -> tuple[int, int, int, int] | None:
    """``"0.9.6"`` vira ``(0, 9, 6, 0)``; o que não é número separado por ponto vira ``None``."""
    if not _VERSAO_DO_HEFESTO.match(texto):
        return None
    partes = [int(x) for x in texto.split(".")]
    partes += [0] * (4 - len(partes))
    return partes[0], partes[1], partes[2], partes[3]


def versao_do_hefesto() -> str:
    """A versão do Hefesto que roda, a que o manifesto compara com o ``hefesto`` dele."""
    from hefesto_dualsense4unix import __version__

    return str(__version__)


def hefesto_aceita(minima: str, atual: str | None = None) -> bool:
    """Este Hefesto (``atual``, ou o que roda) é igual ou mais novo que o ``minima`` pedido?
    Versão que não se lê não barra: quem barra é o campo do manifesto, com a frase dele."""
    pedida = _numeros_da_versao(minima)
    em_uso = _numeros_da_versao(atual if atual is not None else versao_do_hefesto())
    return pedida is None or em_uso is None or em_uso >= pedida


def pedido_do_hefesto(minima: str) -> str:
    return f"pede o Hefesto {minima} ou mais novo"


def frase_do_hefesto(nome: str, minima: str) -> str:
    """A recusa de quem pede um Hefesto mais novo, a mesma na linha de comando e na tela."""
    return f"«{nome}» {pedido_do_hefesto(minima)}."


def _nome_do_bruto(bruto: dict[str, Any]) -> str:
    nome = bruto.get("nome")
    nome = " ".join(nome.split())[:60] if isinstance(nome, str) and nome.strip() else ""
    return nome or NOME_DA_EXTENSAO_SEM_NOME


def _recusar_o_hefesto_velho(bruto: dict[str, Any]) -> None:
    """Lido ANTES de validar os campos: a extensão feita para um Hefesto mais novo traz campo que
    este não conhece, e a recusa certa é a versão, não o campo."""
    minima = bruto.get("hefesto")
    if not isinstance(minima, str) or hefesto_aceita(minima.strip()):
        return
    minima = minima.strip()[:20]
    raise ManifestoRecusadoError(frase_do_hefesto(_nome_do_bruto(bruto), minima),
                                 pedido=pedido_do_hefesto(minima))


def _recusar_a_porta_nova(bruto: dict[str, Any]) -> None:
    """A faixa da ``api`` acima da porta, lida ANTES dos campos; a ilegível fica para o esquema."""
    faixa = bruto.get("api")
    if not isinstance(faixa, str) or not all(
            _CLAUSULA_DA_FAIXA.match(parte.strip()) for parte in faixa.split(",")):
        return
    if not aceita_a_api(faixa):
        faixa = faixa.strip()[:40]
        raise ManifestoRecusadoError(_frase_da_porta(_nome_do_bruto(bruto), faixa),
                                     pedido=_pedido_da_porta(faixa))


def _versao_do_bruto(bruto: dict[str, Any]) -> str:
    """A versão do JSON quando é um texto curto de uma linha; senão vazio."""
    versao = bruto.get("versao")  # (noqa-acento)
    if not isinstance(versao, str):
        return ""
    versao = versao.strip()
    return versao if 0 < len(versao) <= 40 and versao.isprintable() else ""


def permissao_valida(palavra: str) -> bool:
    """A palavra é uma permissão que este Hefesto sabe mostrar e conferir?"""
    return palavra in _O_QUE_DEIXA


def o_que_a_permissao_deixa(palavra: str) -> str:
    """A frase curta que a tela mostra ao lado da permissão, antes do «sim»."""
    if palavra.startswith(PREFIXO_DO_APARELHO):
        classe, _, vid_pid = palavra.removeprefix(PREFIXO_DO_APARELHO).partition(":")
        return f"Abrir o aparelho {classe} {vid_pid}."
    prefixo, _, valor = palavra.partition(":")
    if f"{prefixo}:" in _FRASE_DO_ALCANCE:
        porta, udp, _ = valor.partition("/udp")
        return _FRASE_DO_ALCANCE[f"{prefixo}:"].format(valor, f"UDP {porta}" if udp else porta)
    return _O_QUE_DEIXA.get(palavra, palavra)


PREFIXO_DO_APARELHO = "aparelho:"

PREFIXO_DO_COMANDO = "comando:"

PREFIXO_DA_PORTA_DA_CASA = "porta-da-casa:"

PREFIXO_DA_PORTA_PARA_A_CASA = "porta-para-a-casa:"

PREFIXO_DO_FIXADOR = "fixador:"

PREFIXO_DA_FONTE = "fonte:"

PREFIXO_DOS_ATALHOS = "atalhos-dos-jogos:"

ALCANCE_DOS_ATALHOS = PREFIXO_DOS_ATALHOS + "menu"

_FRASE_DO_ALCANCE = {
    PREFIXO_DO_COMANDO: "Abrir fora da caixa: {0}.",
    PREFIXO_DA_PORTA_DA_CASA: "Alcançar a porta {1} deste computador.",
    PREFIXO_DA_PORTA_PARA_A_CASA: "Abrir a porta {1} aos programas deste computador.",
    PREFIXO_DO_FIXADOR: "Fixar o Proton dos jogos com: {0}.",
    PREFIXO_DA_FONTE: "Alcançar ~/{0}.",
    PREFIXO_DOS_ATALHOS: "Pôr no menu de aplicativos um atalho para cada jogo instalado.",
}


def aparelhos_do_sim(manifesto: Manifesto) -> list[str]:
    """Cada aparelho declarado como ``classe:vid:pid``: o «sim» de ``aparelhos`` vale para eles."""
    if "aparelhos" not in manifesto.permissoes:
        return []
    return [f"{a.classe}:{a.vid}:{a.pid}" for a in manifesto.aparelhos]


def _textos(bruto: object) -> list[str]:
    if not isinstance(bruto, list):
        return []
    return list(dict.fromkeys(x.strip() for x in bruto if isinstance(x, str) and x.strip()))


def _porta(porta: PortaDeclarada) -> str:
    return f"{porta.porta}/udp" if porta.udp else str(porta.porta)


def configuracao_do_lancador(manifesto: Manifesto) -> tuple[str, ...]:
    """O comando de configuração que a engrenagem de uma extensão de lançador abre;
    vazio sem ele, ou quando o bloco não o traz em forma de comando."""
    bruto = (manifesto.lancador or {}).get("configuracao")  # (noqa-acento)
    if (isinstance(bruto, list) and bruto
            and all(isinstance(x, str) and x.strip() for x in bruto)):
        return tuple(bruto)
    return ()


def tem_o_que_ajustar(manifesto: Manifesto) -> bool:
    """A janela da extensão teria o que mostrar: opções, ações, o «Agora», o «Parar tudo», os
    aparelhos, os controles ou a página própria; sem nenhuma, diria que não há o que ajustar."""
    return bool(manifesto.opcoes or manifesto.acoes or manifesto.agora or manifesto.parar_tudo
                or manifesto.aparelhos_acoes or manifesto.aparelhos_controles
                or manifesto.pagina or "tema" in manifesto.tipos)


def _fontes_do_sim(fontes: list[str]) -> list[str]:
    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import _fonte_na_home

    lar = Path.home()
    return [x for x in (_fonte_na_home(f, lar) for f in fontes) if x is not None]


def alcances_do_sim(manifesto: Manifesto) -> list[str]:
    """O que alarga o alcance da extensão sem ser permissão: cada comando aberto fora da
    caixa, cada porta de cada lado, o fixador e cada fonte dos blocos do lançador."""
    lancador = manifesto.lancador or {}
    fixador = lancador.get("fixador")
    blocos = [b for b in (lancador.get("leitor"), fixador, lancador.get("configurador"))
              if isinstance(b, dict)]
    portas = manifesto.portas or Portas()
    executar = fixador.get("executar") if isinstance(fixador, dict) else None
    return [
        *(PREFIXO_DO_COMANDO + c for c in _textos(lancador.get("comandos"))),
        *([PREFIXO_DO_COMANDO + " ".join(configuracao_do_lancador(manifesto))]
          if configuracao_do_lancador(manifesto) else []),
        *(PREFIXO_DA_PORTA_DA_CASA + _porta(p) for p in portas.da_casa),
        *(PREFIXO_DA_PORTA_PARA_A_CASA + _porta(p) for p in portas.para_a_casa),
        *([PREFIXO_DO_FIXADOR + " ".join(x for x in executar if isinstance(x, str))]
          if isinstance(executar, list) else []),
        *dict.fromkeys(PREFIXO_DA_FONTE + f for b in blocos
                       for f in _fontes_do_sim(_textos(b.get("fontes")))),
        *([ALCANCE_DOS_ATALHOS] if lancador.get("atalhos_dos_jogos") is True else []),
    ]


PERMISSOES_FORA_DA_PORTA = (
    "bluetooth", "tema", "jogos", "aparelhos", "rede:nenhuma", "rede:maquina",
    "rede:local", "rede:internet")


def passa_pela_porta(manifesto: Manifesto) -> bool:
    """A extensão com processo que declara permissão que só se exerce pela porta (ler, escrever,
    publicar, pedir, lançador): a que fala com o BlueZ, a rede, o ``/sys`` ou as pastas dos jogos
    por conta própria pode nunca se apresentar, e o manifesto a deixa de fora."""
    return manifesto.processo is not None and any(
        p not in PERMISSOES_FORA_DA_PORTA for p in manifesto.permissoes)


def pedidos_do_sim(manifesto: Manifesto) -> list[str]:
    """O que o «sim» cobre: as permissões, com ``aparelhos`` cada aparelho declarado, e os
    alcances (:func:`alcances_do_sim`)."""
    return [*manifesto.permissoes, *(PREFIXO_DO_APARELHO + a for a in aparelhos_do_sim(manifesto)),
            *alcances_do_sim(manifesto)]


def aceitos_do_sim(permissoes_aceitas: list[str], aparelhos_aceitos: list[str] | None,
                   alcances_aceitos: list[str] | None = None) -> list[str]:
    """O que o «sim» gravado cobre, na mesma forma de :func:`pedidos_do_sim`."""
    return [*permissoes_aceitas, *(PREFIXO_DO_APARELHO + a for a in aparelhos_aceitos or []),
            *(alcances_aceitos or [])]


def permissoes_novas(aceitas: list[str] | tuple[str, ...], pedidas: list[str]) -> list[str]:
    """O que ``pedidas`` acrescenta a ``aceitas``: é isto que volta a pedir o «sim»."""
    ja = set(aceitas)
    return [p for p in pedidas if p not in ja and p != "rede:nenhuma"]


class Processo(BaseModel):
    """O comando que o supervisor abre, relativo à pasta da modificação."""

    model_config = ConfigDict(extra="forbid")

    executar: list[str] = Field(min_length=1)

    @field_validator("executar")
    @classmethod
    def _dentro_da_pasta(cls, valor: list[str]) -> list[str]:
        return _comando_dentro_da_pasta(valor, "processo.executar")


def _comando_dentro_da_pasta(valor: list[str], campo: str) -> list[str]:
    """O primeiro da linha é um arquivo da pasta da modificação ou um nome do ``PATH``."""
    primeiro = valor[0]
    if not primeiro.strip():
        raise ValueError(f"{campo} começa vazio")
    if primeiro.startswith("/") or ".." in Path(primeiro).parts:
        raise ValueError(f"{campo} aponta para fora da pasta da modificação")
    return valor


class Opcao(BaseModel):
    """Uma opção que a modificação declara e a tela mostra no botão de configurações."""

    model_config = ConfigDict(extra="forbid")

    id: str
    rotulo: Texto = Field(min_length=1, max_length=60)
    tipo: Literal[
        "escolha", "ligado", "numero", "cor", "deslizante", "jogos", "css", "endereco", "por_botao",
        "livre", "importar", "memoria",
    ]
    escolhas: list[str] = Field(default_factory=list)
    padrao: (str | bool | float | list[str] | dict[str, str] | dict[str, list[list[float]]]
             | None) = None
    formas: dict[str, list[list[float]]] = Field(default_factory=dict)
    botoes: list[str] = Field(default_factory=list)
    minimo: float | None = None
    maximo: float | None = None
    passo: float | None = None
    grupo: Texto | None = Field(default=None, min_length=1, max_length=30)
    modos: bool = False
    aparece_com: dict[str, str | bool | list[str]] | None = None
    dica: Texto | None = Field(default=None, min_length=1, max_length=120)
    unidade: str | None = Field(default=None, min_length=1, max_length=4)
    zero: str | None = Field(default=None, min_length=1, max_length=24)
    degraus: int | None = Field(default=None, ge=1, le=1000)
    formato: Literal["tema", "logo", "json"] | None = None
    herda: dict[str, dict[str, str | bool]] | None = None
    cartao: Texto | None = Field(default=None, min_length=1, max_length=30)
    canal: Literal["haptica", "vibracao", "gatilho", "luz", "leds", "som", "mira",
                   "microfone"] | None = None
    marca: str | None = Field(default=None, min_length=1, max_length=12)
    desligada: str | None = Field(default=None, min_length=1, max_length=FRASE_DA_ABA_DESLIGADA)

    @field_validator("id")
    @classmethod
    def _chave(cls, valor: str) -> str:
        if not _CHAVE_DE_LANCADOR.match(valor):
            raise ValueError("id da opção fora da forma de chave")
        return valor

    @field_validator("herda")
    @classmethod
    def _herda_de_outra_extensao(cls, valor: dict[str, dict[str, str | bool]] | None
                                 ) -> dict[str, dict[str, str | bool]] | None:
        """``{opção da antiga: {valor antigo em JSON: valor daqui}}``, lido pelo ``substitui``."""
        for antiga, mapa in (valor or {}).items():
            if not _CHAVE_DE_LANCADOR.match(antiga) or not mapa:
                raise ValueError(f"herda: «{antiga}» precisa de um id e de ao menos um valor")
        return valor

    @field_validator("aparece_com", mode="before")
    @classmethod
    def _aparece_com_sem_conversao(cls, bruto: Any, info: ValidationInfo) -> Any:
        """O valor pedido chega como foi escrito: o ``1`` não vira ``true``."""
        for alvo, valor in (bruto.items() if isinstance(bruto, dict) else ()):
            if not (isinstance(valor, (str, bool)) or (
                    isinstance(valor, list) and all(isinstance(v, str) for v in valor))):
                raise ValueError(f"a opção {info.data.get('id')} aparece com {alvo!r} valendo "
                                 f"{valor!r}: um texto, uma lista deles, true ou false")
        return bruto

    @model_validator(mode="after")
    def _escolhas_da_escolha(self) -> Opcao:
        if self.tipo == "escolha" and not self.escolhas:
            raise ValueError(f"a opção {self.id} é de escolha e não lista as escolhas")
        if self.tipo == "cor" and self.padrao is not None and not (
            isinstance(self.padrao, str) and COR_HEXA.match(self.padrao)
        ):
            raise ValueError(f"a opção {self.id} é de cor e o padrão não é #rrggbb")
        if self.tipo == "deslizante":
            self._conferir_o_deslizante()
        elif (self.minimo, self.maximo, self.passo) != (None, None, None):
            raise ValueError(f"a opção {self.id} não é deslizante e declara faixa ou passo")
        elif self.unidade is not None or self.zero is not None:
            raise ValueError(f"a opção {self.id} não é deslizante e declara unidade ou zero")
        elif self.degraus is not None:
            raise ValueError(f"a opção {self.id} não é deslizante e declara degraus")
        if self.tipo == "memoria" and self.padrao is not None:
            raise ValueError(f"a opção {self.id} é a memória do jogo em cena e não tem padrão")
        if self.desligada is not None and self.tipo != "ligado":
            raise ValueError(f"a opção {self.id} não é ligado e declara a frase da aba desligada")
        if (self.tipo == "importar") != (self.formato is not None) or (
                self.tipo == "importar" and self.padrao not in (None, "")):
            raise ValueError(f"a opção {self.id}: importar e formato andam juntos, sem padrão")
        if self.tipo == "jogos":
            self._conferir_os_jogos()
        elif isinstance(self.padrao, list):
            raise ValueError(f"a opção {self.id} não é de jogos e o padrão é uma lista")
        if self.tipo == "por_botao":
            self._conferir_o_por_botao()
        elif self.formas or self.botoes or (isinstance(self.padrao, dict) and self.tipo != "livre"):
            raise ValueError(f"a opção {self.id} não é por_botao e declara formas ou botões")
        if self.aparece_com is not None:
            self._conferir_o_aparece_com()
        if self.tipo == "livre":
            self._conferir_o_livre()
        elif self.modos:
            raise ValueError(f"a opção {self.id} não é livre e declara modos")
        if self.tipo == "endereco" and self.padrao is not None and not (
            isinstance(self.padrao, str)
            and (not self.padrao or endereco_valido(self.padrao) is not None)
        ):
            raise ValueError(f"a opção {self.id} é de endereço e o padrão não é host:porta")
        return self

    def _conferir_o_por_botao(self) -> None:
        if not self.formas or len(self.formas) > FORMAS_POR_OPCAO:
            raise ValueError(f"o por_botao {self.id} declara de 1 a {FORMAS_POR_OPCAO} formas")
        for nome, passos in self.formas.items():
            if not forma_valida(nome, passos):
                raise ValueError(f"a forma «{nome}» de {self.id} pede [força 0..1, segundos]")
        estranhos = [b for b in self.botoes if b not in BOTOES_DO_POR_BOTAO]
        if estranhos or len(set(self.botoes)) != len(self.botoes):
            raise ValueError(f"o por_botao {self.id} lista botão desconhecido ou repetido")
        if self.padrao is None:
            return
        if not isinstance(self.padrao, dict) or any(
            b not in self.botoes_da_janela or f not in self.formas for b, f in self.padrao.items()
        ):
            raise ValueError(f"o padrão do por_botao {self.id} é {{botão: forma declarada}}")

    def _conferir_o_aparece_com(self) -> None:
        """A forma do ``aparece_com`` que se confere sem as outras opções."""
        assert self.aparece_com is not None
        if not self.aparece_com:
            raise ValueError(f"o aparece_com de {self.id} está vazio")
        if self.id in self.aparece_com:
            raise ValueError(f"a opção {self.id} aparece consigo mesma")
        if self.tipo == "livre":
            raise ValueError(f"o livre {self.id} mora na faixa de baixo e não declara aparece_com")

    def _conferir_o_livre(self) -> None:
        """O ``livre``: o controle ao vivo da faixa de baixo da janela. O valor são as formas
        gravadas, ``{nome: [[força, segundos], ...]}``, até 16; sem escolhas."""
        if self.escolhas:
            raise ValueError(f"o livre {self.id} não lista escolhas")
        if self.padrao is None:
            return
        if not isinstance(self.padrao, dict) or len(self.padrao) > FORMAS_POR_OPCAO or not all(
                forma_valida(n, f) for n, f in self.padrao.items()):
            raise ValueError(f"o padrão do livre {self.id} é {{nome: [[força 0..1, segundos]]}}")

    @property
    def botoes_da_janela(self) -> tuple[str, ...]:
        """Os botões do ``por_botao``, na ordem declarada; sem a lista, todos os do tópico."""
        return tuple(self.botoes) if self.botoes else BOTOES_DO_POR_BOTAO

    def _conferir_o_deslizante(self) -> None:
        if self.minimo is None or self.maximo is None or self.passo is None:
            raise ValueError(f"o deslizante {self.id} precisa de mínimo, máximo e passo")
        if not self.minimo < self.maximo or self.passo <= 0:
            raise ValueError(f"o deslizante {self.id} tem a faixa ou o passo fora de ordem")
        if isinstance(self.padrao, bool) or not isinstance(self.padrao, (int, float)):
            raise ValueError(f"o deslizante {self.id} precisa do padrão: a posição inicial")
        if not self.minimo <= self.padrao <= self.maximo:
            raise ValueError(f"o padrão do deslizante {self.id} está fora da faixa")
        if self.zero is not None and self.minimo != 0:
            raise ValueError(f"o deslizante {self.id} declara zero e o mínimo não é 0")
        if self.degraus is not None and self.unidade is not None:
            raise ValueError(f"o deslizante {self.id} declara degraus e unidade")

    def _conferir_os_jogos(self) -> None:
        if self.padrao is None:
            return
        if not isinstance(self.padrao, list) or not all(
            isinstance(x, str) and CHAVE_DE_JOGO.match(x) for x in self.padrao
        ):
            raise ValueError(f"o padrão da opção {self.id} é uma lista de chaves de jogo")


class Acao(BaseModel):
    """Um botão da janela que AGE: o clique vai à extensão como o evento ``extensao.acao``.

    ``pedida`` desenha o botão só quando o estado o pede (``copia`` copia o texto dele à
    área de transferência); ``dica`` é o texto do ponteiro sobre o botão."""

    model_config = ConfigDict(extra="forbid")

    id: str
    rotulo: Texto = Field(min_length=1, max_length=30)
    grupo: Texto | None = Field(default=None, min_length=1, max_length=30)
    icone: Literal["procurar", "testar", "esquecer", "ligar", "atualizar"] | None = None
    responde: bool = False
    cartao: Texto | None = Field(default=None, min_length=1, max_length=30)
    pedida: bool = False
    copia: bool = False
    dica: Texto | None = Field(default=None, min_length=1, max_length=120)

    @field_validator("id")
    @classmethod
    def _chave(cls, valor: str) -> str:
        if not _CHAVE_DE_LANCADOR.match(valor):
            raise ValueError("id da ação fora da forma de chave")
        return valor

    @model_validator(mode="after")
    def _copia_so_pedida(self) -> Acao:
        if self.copia and (not self.pedida or self.responde):
            raise ValueError(f"a ação {self.id} copia o texto do estado: é pedida e não responde")
        return self


class BarraDoAparelho(BaseModel):
    """A barra de cada aparelho gerido, numa linha própria do cartão, abaixo do nome: o valor é do
    aparelho e vem no ``barra`` do aparelho em ``acessorios.estado``. Arrastar e soltar chegam à
    extensão como a ``extensao.acao`` de ``id``, com ``alvo``, ``valor`` (número da faixa) e
    ``soltou``."""

    model_config = ConfigDict(extra="forbid")

    id: str
    rotulo: Texto = Field(min_length=1, max_length=20)
    minimo: float
    maximo: float
    passo: float = Field(gt=0)
    degraus: int | None = Field(default=None, ge=1, le=1000)
    dica: Texto | None = Field(default=None, min_length=1, max_length=120)

    @field_validator("id")
    @classmethod
    def _chave(cls, valor: str) -> str:
        if not _CHAVE_DE_LANCADOR.match(valor):
            raise ValueError("id da barra do aparelho fora da forma de chave")
        return valor

    @model_validator(mode="after")
    def _faixa_em_ordem(self) -> BarraDoAparelho:
        if not self.minimo < self.maximo:
            raise ValueError(f"a barra {self.id} dos aparelhos tem a faixa fora de ordem")
        return self

    def valor_na_faixa(self, valor: Any) -> bool:
        """O ``valor`` é um número dentro da faixa da barra."""
        return (not isinstance(valor, bool) and isinstance(valor, (int, float))
                and math.isfinite(valor) and self.minimo <= valor <= self.maximo)


class AcoesDosAparelhos(BaseModel):
    """Os aparelhos que a extensão devolve em ``acessorios.estado``, com uma ação por botão.

    A ação ``ligar`` é a chave do cartão (o ``ligado`` do aparelho); as outras são botões. Com
    ``grupo``, a lista mora naquela aba da janela; sem ele, na coluna «Agora». A ``barra`` é a
    de cada aparelho, no cartão dele: pede o ``grupo``.
    """

    model_config = ConfigDict(extra="forbid")

    grupo: Texto | None = Field(default=None, min_length=1, max_length=30)
    acoes: list[Acao] = Field(min_length=1, max_length=ACOES_DO_APARELHO)
    barra: BarraDoAparelho | None = None

    @model_validator(mode="after")
    def _sem_grupo_na_acao(self) -> AcoesDosAparelhos:
        if any(a.grupo or a.cartao for a in self.acoes):
            raise ValueError(
                "a ação do aparelho mora no cartão dele e não declara grupo nem cartao")
        if any(a.pedida for a in self.acoes):
            raise ValueError("a ação do aparelho aparece com o aparelho e não declara pedida")
        if len({a.id for a in self.acoes}) != len(self.acoes):
            raise ValueError("ação repetida nos aparelhos")
        if self.barra is not None and self.grupo is None:
            raise ValueError("a barra dos aparelhos mora no cartão e pede o grupo")
        if self.barra is not None and any(a.id == self.barra.id for a in self.acoes):
            raise ValueError(f"a barra dos aparelhos repete o id da ação {self.barra.id}")
        return self

    @property
    def ids(self) -> tuple[str, ...]:
        """Os ids das ações e o da barra: nenhum controle de aparelho os repete."""
        return (*(a.id for a in self.acoes), *((self.barra.id,) if self.barra else ()))


class ControlesDosAparelhos(BaseModel):
    """A aba em que moram os ``controles`` que cada aparelho do ``acessorios.estado`` declara: um
    cartão por aparelho com controles, e a aba só aparece quando algum deles tem."""

    model_config = ConfigDict(extra="forbid")

    grupo: Texto = Field(min_length=1, max_length=30)


class LigaDaConexao(BaseModel):
    """O que uma linha da coluna das conexões liga no clique: a opção ``ligado`` (``liga``) e,
    com ``escolha``, a opção ``escolha`` cujo valor a linha oferece pelo nome."""

    model_config = ConfigDict(extra="forbid")

    liga: str = Field(min_length=1, max_length=40)
    escolha: str | None = Field(default=None, min_length=1, max_length=40)


CONEXOES_DA_JANELA = 8

SUFIXOS_DA_PAGINA = (".html", ".htm")
ROTULO_DA_PAGINA = 40
ALTURA_DA_PAGINA = (80, 720)
TETO_DO_ARQUIVO_DA_PAGINA = 1_048_576


class Pagina(BaseModel):
    """A página própria da extensão: um HTML da pasta do código, mostrado isolado abaixo das
    opções da janela, que fala só com a própria extensão (``extensao.mensagem``)."""

    model_config = ConfigDict(extra="forbid")

    arquivo: str = Field(min_length=1, max_length=200)
    rotulo: Texto = Field(min_length=1, max_length=ROTULO_DA_PAGINA)
    altura_max: int = Field(ge=ALTURA_DA_PAGINA[0], le=ALTURA_DA_PAGINA[1])

    @field_validator("arquivo")
    @classmethod
    def _html_dentro_da_pasta(cls, valor: str) -> str:
        caminho = Path(valor)
        if valor.startswith("/") or "\\" in valor or ".." in caminho.parts:
            raise ValueError("pagina.arquivo aponta para fora da pasta do código")
        if caminho.suffix.lower() not in SUFIXOS_DA_PAGINA:
            raise ValueError("pagina.arquivo precisa ser um arquivo .html")
        return valor


def arquivo_da_pagina(pasta: Path, pagina: Pagina) -> Path:
    """O arquivo da página, conferido: dentro da pasta (inclusive por link), um arquivo comum, até
    ``TETO_DO_ARQUIVO_DA_PAGINA`` bytes e em UTF-8; recusa com :class:`ManifestoRecusadoError`."""
    raiz = pasta.resolve()
    alvo = (pasta / pagina.arquivo).resolve()
    if not alvo.is_relative_to(raiz):
        raise ManifestoRecusadoError("A página da extensão aponta para fora da pasta do código.")
    try:
        if not alvo.is_file():
            raise PaginaQueFaltaError(
                f"A página da extensão ({pagina.arquivo}) não está na pasta do código.")
        if alvo.stat().st_size > TETO_DO_ARQUIVO_DA_PAGINA:
            raise ManifestoRecusadoError("A página da extensão passa de 1 MB.")
        texto = alvo.read_bytes().decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ManifestoRecusadoError("A página da extensão não é HTML em UTF-8.") from exc
    except OSError as exc:
        raise ManifestoRecusadoError("A página da extensão não pôde ser lida.") from exc
    if "<" not in texto:
        raise ManifestoRecusadoError("A página da extensão não é HTML.")
    return alvo


def texto_da_pagina(pasta: Path, pagina: Pagina) -> str:
    """O HTML da página, conferido por :func:`arquivo_da_pagina`; só recusa com
    :class:`ManifestoRecusadoError`."""
    alvo = arquivo_da_pagina(pasta, pagina)
    try:
        return alvo.read_bytes().decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ManifestoRecusadoError("A página da extensão não é HTML em UTF-8.") from exc
    except OSError as exc:
        raise ManifestoRecusadoError("A página da extensão não pôde ser lida.") from exc

ABAS_DO_MODO = ("02", "03", "04", "05", "10")
ROTULO_DO_MODO_DE_ABA = 20
DICA_DO_MODO_DE_ABA = 120
PREFIXO_DO_MODO_DE_EXTENSAO = "extensao:"


class ModoDeAba(BaseModel):
    """O modo que a extensão traz, irmão do Modo automático nas abas listadas."""

    model_config = ConfigDict(extra="forbid")

    id: str
    rotulo: Texto = Field(min_length=1, max_length=ROTULO_DO_MODO_DE_ABA)
    dica: Texto = Field(min_length=1, max_length=DICA_DO_MODO_DE_ABA)
    abas: list[Literal["02", "03", "04", "05", "10"]] = Field(min_length=1)

    @field_validator("id")
    @classmethod
    def _id_curto(cls, valor: str) -> str:
        if not _CHAVE_DE_LANCADOR.match(valor):
            raise ValueError("modos_de_aba: id fora da forma: minúsculas, dígitos, - e _, até 32")
        return valor

    @field_validator("abas")
    @classmethod
    def _abas_sem_repetir(cls, valor: list[str]) -> list[str]:
        if len(set(valor)) != len(valor):
            raise ValueError("modos_de_aba: aba repetida")
        return valor


ROTULO_DO_ESTILO = 30
PORQUE_DO_ESTILO = 120


class EstiloDeclarado(BaseModel):
    """O estilo de jogo que a extensão traz: existe com a extensão instalada e aparece ligada.

    ``cor`` é a família da luz (as quatro cores dos jogadores nascem da família), ``gatilho`` um dos
    acionamentos que o catálogo já usa, ``sem_timbre`` deixa o rumble sem timbre, ``pulso`` libera
    o ``luz.pulso`` neste estilo e ``botoes`` dá o molde de botões do Mapa do controle.
    """

    model_config = ConfigDict(extra="forbid")

    chave: str
    rotulo: Texto = Field(min_length=1, max_length=ROTULO_DO_ESTILO)
    cor: tuple[int, int, int]
    brilho: float = Field(default=1.0, gt=0, le=1)
    gatilho: str = "Off"
    vibracao: Literal["economia", "balanceado", "max"] = "balanceado"
    porque: Texto = Field(default="", max_length=PORQUE_DO_ESTILO)
    sem_timbre: bool = False
    pulso: bool = False
    botoes: dict[str, str] | None = None

    @field_validator("chave")
    @classmethod
    def _chave_fora_do_catalogo(cls, valor: str) -> str:
        from hefesto_dualsense4unix.profiles.estilos_de_jogo import ESTILOS, SAIU_DO_CATALOGO

        if not _CHAVE_DE_LANCADOR.match(valor):
            raise ValueError("estilos: chave fora da forma: minúsculas, dígitos, - e _, até 32")
        if valor in {e.chave for e in ESTILOS} or valor in SAIU_DO_CATALOGO:
            raise ValueError(f"estilos: «{valor}» já é um estilo do Hefesto")
        return valor

    @field_validator("rotulo")
    @classmethod
    def _rotulo_fora_do_catalogo(cls, valor: str) -> str:
        from hefesto_dualsense4unix.profiles.estilos_de_jogo import ESTILOS

        if valor in {e.rotulo for e in ESTILOS}:
            raise ValueError(f"estilos: o rótulo «{valor}» já é de um estilo do Hefesto")
        return valor

    @field_validator("cor")
    @classmethod
    def _cor_de_luz(cls, valor: tuple[int, int, int]) -> tuple[int, int, int]:
        if not all(0 <= c <= 255 for c in valor):
            raise ValueError("estilos: a cor pede três números de 0 a 255")
        return valor

    @field_validator("gatilho")
    @classmethod
    def _gatilho_do_catalogo(cls, valor: str) -> str:
        from hefesto_dualsense4unix.profiles.estilos_de_jogo import GATILHOS_DO_CATALOGO

        if valor not in GATILHOS_DO_CATALOGO:
            raise ValueError(
                f"estilos: gatilho fora da lista: {', '.join(sorted(GATILHOS_DO_CATALOGO))}")
        return valor

    @field_validator("botoes")
    @classmethod
    def _botoes_de_um_perfil(cls, valor: dict[str, str] | None) -> dict[str, str] | None:
        from hefesto_dualsense4unix.profiles.schema import MatchManual, Profile

        if valor is None:
            return None
        if not valor:
            raise ValueError("estilos: botoes vazio; sem molde, omita o campo")
        try:
            Profile(name="molde", match=MatchManual(), button_actions=valor)
        except ValidationError as exc:
            raise ValueError("estilos: botoes fora do que um perfil aceita") from exc
        return valor

    @model_validator(mode="after")
    def _quatro_cores_distintas(self) -> EstiloDeclarado:
        from hefesto_dualsense4unix.profiles.estilos_de_jogo import as_quatro

        as_quatro(self.estilo())
        return self

    def estilo(self) -> Any:
        """O :class:`Estilo` que o catálogo passa a conhecer."""
        from hefesto_dualsense4unix.profiles.estilos_de_jogo import trazido

        return trazido(self.chave, self.rotulo, cor=self.cor, brilho=self.brilho,
                       gatilho=self.gatilho, vibracao=self.vibracao, porque=self.porque,
                       sem_timbre=self.sem_timbre, pulso=self.pulso)

    def molde(self) -> Any:
        """O molde de botões do Mapa do controle que vem com o estilo, ou ``None``."""
        from hefesto_dualsense4unix.profiles.loader import MoldeDePerfil

        if self.botoes is None:
            return None
        return MoldeDePerfil(self.chave, self.rotulo, dict(self.botoes),
                             so_com_o_estilo=self.chave)


SINAIS_DA_RECEITA = 8


class ReceitaDeAmbiente(BaseModel):
    """A receita de ambiente que a extensão traz, com a forma de uma linha da tabela do produto
    (``docs/data/receitas-de-ambiente.csv``): o sinal no disco do jogo liga o
    ``WINEDLLOVERRIDES`` daquele jogo enquanto a extensão está ligada. A peça é o próprio sinal
    (``@sinal``) ou um arquivo ao lado do executável; a peça do Hefesto é só da tabela.
    """

    model_config = ConfigDict(extra="forbid")

    id: str
    sinais: list[str] = Field(min_length=1, max_length=SINAIS_DA_RECEITA)
    variavel: Literal["WINEDLLOVERRIDES"] = "WINEDLLOVERRIDES"
    valor: str = Field(min_length=1, max_length=200)
    peca: str = "@sinal"

    @model_validator(mode="after")
    def _pela_regra_da_tabela(self) -> ReceitaDeAmbiente:
        from hefesto_dualsense4unix.integrations.receitas_de_ambiente import (
            PECA_E_O_SINAL,
            linha_valida,
        )

        if not _CHAVE_DE_LANCADOR.match(self.id):
            raise ValueError(
                "receitas_de_ambiente: id fora da forma: minúsculas, dígitos, - e _, até 32")
        if self.peca.startswith("@") and self.peca != PECA_E_O_SINAL:
            raise ValueError("receitas_de_ambiente: a peça é o próprio sinal (@sinal) ou um "
                             "arquivo ao lado do executável")
        if linha_valida(self.linha()) is None:
            raise ValueError(f"receitas_de_ambiente: «{self.id}» fora da regra da tabela (o "
                             "sinal fica dentro da pasta do jogo e o valor é um override do Wine)")
        return self

    def linha(self, dono: str = "") -> dict[str, str]:
        """A receita na forma da linha da tabela; com ``dono``, o id leva o da extensão."""
        return {"id": f"{dono}:{self.id}" if dono else self.id, "sinais": "|".join(self.sinais),
                "variavel": self.variavel, "valor": self.valor, "peca": self.peca}


PORTAS_POR_LADO = 8

PRIMEIRA_PORTA_DA_PONTE = 1024


class PortaDeclarada(BaseModel):
    """Uma porta de loopback que a caixa com rede abre, com o nome que o «sim» mostra.

    Cada entrada é um protocolo: TCP, ou UDP com ``udp``.
    """

    model_config = ConfigDict(extra="forbid")

    porta: int = Field(strict=True, ge=1, le=65535)
    nome: Texto = Field(min_length=1, max_length=60)
    udp: bool = Field(default=False, strict=True)

    @field_validator("nome")
    @classmethod
    def _uma_linha(cls, valor: str) -> str:
        if not valor.isprintable() or not valor.strip():
            raise ValueError("portas: o nome é uma linha de texto")
        return valor.strip()


class Portas(BaseModel):
    """As portas de loopback da caixa com rede: o resto do ``127.0.0.1`` da casa fica fechado.

    ``da_casa`` é o serviço da máquina que a extensão alcança; ``para_a_casa`` é a ponte da
    extensão que os programas da máquina alcançam, só no ``127.0.0.1`` da máquina.
    """

    model_config = ConfigDict(extra="forbid")

    da_casa: list[PortaDeclarada] = Field(default_factory=list, max_length=PORTAS_POR_LADO)
    para_a_casa: list[PortaDeclarada] = Field(default_factory=list, max_length=PORTAS_POR_LADO)

    @model_validator(mode="after")
    def _sem_repetir(self) -> Portas:
        numeros = [(p.porta, p.udp) for p in (*self.da_casa, *self.para_a_casa)]
        if len(set(numeros)) != len(numeros):
            raise ValueError("portas: porta repetida")
        baixas = [p.porta for p in self.para_a_casa if p.porta < PRIMEIRA_PORTA_DA_PONTE]
        if baixas:
            raise ValueError(
                f"portas: para_a_casa começa na {PRIMEIRA_PORTA_DA_PONTE} (pediu {baixas[0]})")
        return self


APARELHOS_DECLARADOS = 8

_HEX4 = re.compile(r"^[0-9a-f]{4}\Z")


class AparelhoDeclarado(BaseModel):
    """Um aparelho que a caixa com ``aparelhos`` recebe: a classe do nó e o VID:PID do USB.

    ``pela_porta``: o nó nunca entra na caixa, e a extensão o pede à porta (``aparelho.abrir``),
    inclusive o nó novo do aparelho que reinicia e volta com outro número.
    """

    model_config = ConfigDict(extra="forbid")

    classe: Literal["hidraw", "tty", "usb"]
    vid: str
    pid: str
    nome: Texto = Field(min_length=1, max_length=60)
    pela_porta: bool = False

    @field_validator("vid", "pid")
    @classmethod
    def _hex(cls, valor: str) -> str:
        if not _HEX4.match(valor):
            raise ValueError("aparelhos: vid e pid são quatro dígitos hexadecimais minúsculos")
        return valor

    @field_validator("nome")
    @classmethod
    def _uma_linha(cls, valor: str) -> str:
        if not valor.isprintable() or not valor.strip():
            raise ValueError("aparelhos: o nome é uma linha de texto")
        return valor.strip()


ICONES_DA_EXTENSAO = ("pulso", "paleta", "controle", "portatil", "tomada")
CORES_DA_EXTENSAO = ("pink", "purple", "cyan", "green", "orange", "yellow")
IconeDaExtensao = Literal["pulso", "paleta", "controle", "portatil", "tomada"]
CorDaExtensao = Literal["pink", "purple", "cyan", "green", "orange", "yellow"]

LEVA_DADOS_MAXIMO = 16
_NOME_DE_DADOS = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z")


class Manifesto(BaseModel):
    """O ``hefesto-mod.json`` inteiro."""

    model_config = ConfigDict(extra="forbid")

    id: str
    nome: Texto = Field(min_length=1, max_length=60)
    versao: str = Field(min_length=1, max_length=40)
    api: str
    hefesto: str | None = None
    licenca: str
    descricao: Texto = Field(default="", max_length=400)
    aviso: Texto = Field(default="", max_length=400)
    icone: IconeDaExtensao | None = None
    cor: CorDaExtensao | None = None
    tipos: list[Literal["processo", "lancador", "tema"]] = Field(min_length=1)
    processo: Processo | None = None
    preparar: list[str] | None = None
    desfazer: list[str] | None = None
    permissoes: list[str] = Field(default_factory=list)
    opcoes: list[Opcao] = Field(default_factory=list)
    agora: list[
        Literal["nivel", "perfil", "aparelhos", "conexoes", "linhas",  # (noqa-acento)
                "controle", "clima"]
    ] = Field(default_factory=list)
    conexoes: dict[str, LigaDaConexao] = Field(
        default_factory=dict, max_length=CONEXOES_DA_JANELA)
    parar_tudo: bool = False
    chave: str | None = Field(default=None, min_length=1, max_length=32)
    acoes: list[Acao] = Field(default_factory=list, max_length=ACOES_DA_JANELA)
    aparelhos_acoes: AcoesDosAparelhos | None = None
    aparelhos_controles: ControlesDosAparelhos | None = None
    lancador: dict[str, Any] | None = None
    tema: dict[str, Any] | None = None
    aparelhos: list[AparelhoDeclarado] = Field(default_factory=list,
                                               max_length=APARELHOS_DECLARADOS)
    substitui: list[str] = Field(default_factory=list)
    leva_dados: list[str] = Field(default_factory=list, max_length=LEVA_DADOS_MAXIMO)
    estilos: list[EstiloDeclarado] = Field(default_factory=list)
    receitas_de_ambiente: list[ReceitaDeAmbiente] = Field(default_factory=list, max_length=16)
    modos_de_aba: list[ModoDeAba] = Field(default_factory=list, max_length=1)
    abas: list[Annotated[str, Field(min_length=1, max_length=30)]] = Field(
        default_factory=list, max_length=12)
    pagina: Pagina | None = None
    portas: Portas | None = None
    carregador: str | None = None

    @field_validator("carregador")
    @classmethod
    def _carregador_da_lista(cls, valor: str | None) -> str | None:
        from hefesto_dualsense4unix.integrations.receitas_de_ambiente import CARREGADORES_DE_MOD

        if valor is not None and valor not in CARREGADORES_DE_MOD:
            raise ValueError(f"carregador fora da lista: {', '.join(sorted(CARREGADORES_DE_MOD))}")
        return valor

    @field_validator("hefesto")
    @classmethod
    def _hefesto_e_versao(cls, valor: str | None) -> str | None:
        if valor is not None and _numeros_da_versao(valor) is None:
            raise ValueError("versão fora da forma: números separados por ponto, como 0.9.6")
        return valor

    @field_validator("id")
    @classmethod
    def _id_e_chave(cls, valor: str) -> str:
        if not _CHAVE_DE_LANCADOR.match(valor):
            raise ValueError("id fora da forma: minúsculas, dígitos, - e _, até 32")
        return valor

    @field_validator("api")
    @classmethod
    def _faixa_legivel(cls, valor: str) -> str:
        _clausulas(valor)
        return valor

    @field_validator("licenca")
    @classmethod
    def _spdx(cls, valor: str) -> str:
        if not _SPDX.match(valor):
            raise ValueError("licenca precisa ser um identificador SPDX (ex.: MIT)")
        return valor

    @field_validator("preparar")
    @classmethod
    def _preparo_dentro_da_pasta(cls, valor: list[str] | None) -> list[str] | None:
        if valor is None:
            return None
        if not valor:
            raise ValueError("preparar é uma lista vazia")
        for termo in valor:
            _texto_de_uma_linha(termo)
        return _comando_dentro_da_pasta(valor, "preparar")

    @field_validator("desfazer")
    @classmethod
    def _desfazer_dentro_da_pasta(cls, valor: list[str] | None) -> list[str] | None:
        if valor is None:
            return None
        if not valor:
            raise ValueError("desfazer é uma lista vazia")
        for termo in valor:
            _texto_de_uma_linha(termo)
        return _comando_dentro_da_pasta(valor, "desfazer")

    @field_validator("permissoes")  # (noqa-acento)
    @classmethod
    def _permissoes_conhecidas(cls, valor: list[str]) -> list[str]:
        estranhas = [p for p in valor if not permissao_valida(p)]
        if estranhas:
            raise ValueError(f"permissão desconhecida: {', '.join(estranhas)}")
        if len(set(valor)) != len(valor):
            raise ValueError("permissão repetida")
        if sum(1 for p in valor if p.startswith("rede:")) > 1:
            raise ValueError("mais de um alcance de rede")
        return valor

    @field_validator("substitui")
    @classmethod
    def _substitui_so_ids_de_fora(cls, valor: list[str]) -> list[str]:
        if len(set(valor)) != len(valor):
            raise ValueError("substitui: id repetido")
        de_fabrica = ids_de_fabrica()
        for mod_id in valor:
            if not _CHAVE_DE_LANCADOR.match(mod_id):
                raise ValueError(f"substitui: «{mod_id}» está fora da forma de id")
            if mod_id in de_fabrica:
                raise ValueError(f"substitui: «{mod_id}» vem com o Hefesto e não se substitui")
        return valor

    @field_validator("leva_dados")
    @classmethod
    def _leva_so_nomes_da_pasta_de_dados(cls, valor: list[str]) -> list[str]:
        if len(set(valor)) != len(valor):
            raise ValueError("leva_dados: nome repetido")
        for nome in valor:
            if not _NOME_DE_DADOS.match(nome) or nome in (".", ".."):
                raise ValueError(
                    f"leva_dados: «{nome[:40]}» não é o nome de um arquivo ou pasta de dados")
        return valor

    @field_validator("estilos", mode="before")
    @classmethod
    def _estilos_se_declaram(cls, valor: Any) -> Any:
        if isinstance(valor, list) and any(isinstance(e, str) for e in valor):
            raise ValueError(
                "estilos: o estilo se declara inteiro (chave, rotulo, cor…), não só pela chave")
        return valor

    @field_validator("estilos")
    @classmethod
    def _estilos_sem_repetir(cls, valor: list[EstiloDeclarado]) -> list[EstiloDeclarado]:
        if len({e.chave for e in valor}) != len(valor) or len({e.rotulo for e in valor}) != len(
                valor):
            raise ValueError("estilos: estilo repetido")
        return valor

    @model_validator(mode="after")
    def _processo_quando_e_processo(self) -> Manifesto:
        if self.id in self.substitui:
            raise ValueError("substitui: uma extensão não substitui a si mesma")
        if len(set(self.tipos)) != len(self.tipos):
            raise ValueError("tipo repetido")
        if self.desfazer is not None and self.preparar is None:
            raise ValueError("desfazer pede o preparar: ele desfaz o que o preparo fez")
        if ("processo" in self.tipos) != (self.processo is not None):
            raise ValueError("o tipo processo e o bloco processo andam juntos")
        if len(set(self.agora)) != len(self.agora):
            raise ValueError("pedaço repetido em agora")
        if self.agora and not set(PERMISSOES_DO_ESTADO) & set(self.permissoes):
            raise ValueError(
                "agora pede a permissão publicar:acessorios.estado ou ler:acessorios.gesto")
        if self.portas is not None and self.rede == "nenhuma":
            raise ValueError("portas pede rede:maquina, rede:local ou rede:internet")
        if self.aparelhos and "aparelhos" not in self.permissoes:
            raise ValueError("a lista aparelhos pede a permissão aparelhos")
        chaves = [(a.classe, a.vid, a.pid) for a in self.aparelhos]
        if len(set(chaves)) != len(chaves):
            raise ValueError("aparelhos: aparelho repetido")
        for a in self.aparelhos:
            if a.vid in VIDS_DE_CONTROLE:
                raise ValueError(f"aparelhos: {a.vid}:{a.pid} é da marca de um controle que o "
                                 "Hefesto gerencia, e nenhuma extensão o abre")
        self._conferir_as_acoes_e_o_livre()
        self._conferir_a_chave()
        self._conferir_as_ligas()
        self._conferir_o_aparece_com()
        self._conferir_a_memoria()
        self._conferir_o_lado_e_as_opcoes_do_tema()
        self._conferir_a_opcao_do_css()
        return self

    def _conferir_as_acoes_e_o_livre(self) -> None:
        """As ações, os aparelhos geridos e o ``livre``: a permissão do estado, ids sem repetição,
        o ``cartao`` da ação é o de uma opção e nunca o da ação ``pedida``, um ``livre`` só, e a
        lista sem ``grupo`` só onde a coluna «Agora» mostra os aparelhos."""
        livres = [o.id for o in self.opcoes if o.tipo == "livre"]
        pedem = [nome for nome, tem in (("acoes", bool(self.acoes)),  # (noqa-acento)
                                        ("aparelhos_acoes", self.aparelhos_acoes is not None),
                                        ("aparelhos_controles",
                                         self.aparelhos_controles is not None),
                                        ("o livre", bool(livres))) if tem]
        if pedem and not set(PERMISSOES_DO_ESTADO) & set(self.permissoes):
            raise ValueError(f"{pedem[0]} pede a permissão publicar:acessorios.estado")
        if len(livres) > 1:
            raise ValueError("mais de uma opção livre")
        if len({a.id for a in self.acoes}) != len(self.acoes):
            raise ValueError("ação repetida em acoes")  # (noqa-acento)
        cartoes = {o.cartao for o in self.opcoes if o.cartao}
        sem_cartao = next((a for a in self.acoes if a.cartao and a.cartao not in cartoes), None)
        if sem_cartao is not None:
            raise ValueError(f"a ação {sem_cartao.id} mora no cartão «{sem_cartao.cartao}», que "
                             "nenhuma opção declara")
        pedida = next((a for a in self.acoes if a.pedida and a.cartao), None)
        if pedida is not None:
            raise ValueError(f"a ação {pedida.id} é pedida e mora na barra da aba, sem cartao")
        geridos = self.aparelhos_acoes
        if geridos is not None and geridos.grupo is None and "aparelhos" not in self.agora:
            raise ValueError(
                "aparelhos_acoes sem grupo mora na coluna Agora, e agora não lista aparelhos")

    def _conferir_a_chave(self) -> None:
        """A ``chave`` (o Ligado/Desligado do topo da janela) nomeia uma opção ``ligado`` daqui,
        sempre à vista, e pede a permissão do estado: desligar publica o gesto ``para``, que o
        supervisor confere pelo ``ligado`` do estado."""
        if self.chave is None:
            return
        opcao = next((o for o in self.opcoes if o.id == self.chave), None)
        if opcao is None:
            raise ValueError(f"a chave aponta para a opção {self.chave!r}, que não existe")
        if opcao.tipo != "ligado":
            raise ValueError(f"a chave: a opção {self.chave!r} precisa ser do tipo ligado")
        if opcao.aparece_com:
            raise ValueError(
                f"a chave: a opção {self.chave!r} fica sempre à vista, sem aparece_com")
        if not set(PERMISSOES_DO_ESTADO) & set(self.permissoes):
            raise ValueError("a chave pede a permissão publicar:acessorios.estado")

    def _conferir_as_ligas(self) -> None:
        """Cada linha do mapa das conexões tem id de chave, liga uma opção ``ligado`` daqui (nunca a
        chave do topo) e, com ``escolha``, aponta para uma ``escolha``; e a coluna mostra as
        conexões."""
        if not self.conexoes:
            return
        if "conexoes" not in self.agora:  # (noqa-acento)
            raise ValueError("conexoes pede o pedaço conexoes em agora")  # (noqa-acento)
        por_id = {o.id: o for o in self.opcoes}
        for linha, liga in self.conexoes.items():
            if not _CHAVE_DE_LANCADOR.match(linha):
                raise ValueError(f"a conexão {linha!r} fora da forma de chave")
            opcao = por_id.get(liga.liga)
            if opcao is None or opcao.tipo != "ligado" or opcao.id == self.chave:
                raise ValueError(f"a conexão {linha!r} liga {liga.liga!r}, que não é uma opção "
                                 "ligado daqui (nem a chave)")
            if liga.escolha is not None and getattr(por_id.get(liga.escolha), "tipo",
                                                    None) != "escolha":
                raise ValueError(f"a conexão {linha!r} escolhe {liga.escolha!r}, que não é uma "
                                 "opção escolha daqui")

    @property
    def opcao_da_chave(self) -> Opcao | None:
        """A opção ``ligado`` que a chave do topo da janela liga e desliga, quando declarada."""
        return next((o for o in self.opcoes if o.id == self.chave), None) if self.chave else None

    def _conferir_a_memoria(self) -> None:
        """A opção ``memoria`` (a chave «Memória» do jogo em cena, que só o Hefesto grava): uma
        só, e só com a permissão de ler a memória do jogo."""
        memorias = [o.id for o in self.opcoes if o.tipo == "memoria"]
        if len(memorias) > 1:
            raise ValueError("mais de uma opção de memória")
        if memorias and f"ler:{TOPICO_DA_MEMORIA_DO_JOGO}" not in self.permissoes:
            raise ValueError(f"a opção {memorias[0]} pede a permissão "
                             f"ler:{TOPICO_DA_MEMORIA_DO_JOGO}")

    def _conferir_o_aparece_com(self) -> None:
        """Cada ``aparece_com`` aponta para outra ``escolha`` ou ``ligado`` daqui, com um valor que
        a opção tem, ou para ``@presente``, com os nomes que a extensão publica no estado; nenhuma
        cadeia volta à opção de onde saiu."""
        por_id = {o.id: o for o in self.opcoes}
        for opcao in self.opcoes:
            for alvo, valor in (opcao.aparece_com or {}).items():
                if alvo == PRESENTE_NO_ESTADO:
                    self._conferir_o_presente(opcao.id, valor)
                    continue
                outra = por_id.get(alvo)
                if outra is None:
                    raise ValueError(f"a opção {opcao.id} aparece com {alvo!r}, que não existe")
                if outra.tipo == "ligado":
                    if not isinstance(valor, bool):
                        raise ValueError(
                            f"a opção {opcao.id} aparece com {alvo!r}, que é ligado: true ou false")
                elif outra.tipo == "escolha":
                    valores = valor if isinstance(valor, list) else [valor]
                    if not valores or any(v not in outra.escolhas for v in valores):
                        raise ValueError(f"a opção {opcao.id} aparece com {alvo!r} valendo "
                                         f"{valor!r}, que não é escolha de {alvo!r}")
                else:
                    raise ValueError(f"a opção {opcao.id} aparece com {alvo!r}, que não é "
                                     "escolha nem ligado")
        aponta = {o.id: tuple(a for a in (o.aparece_com or ()) if a != PRESENTE_NO_ESTADO)
                  for o in self.opcoes}
        for inicio in aponta:
            pilha: list[tuple[str, tuple[str, ...]]] = [(inicio, (inicio,))]
            vistos = {inicio}
            while pilha:
                atual, caminho = pilha.pop()
                for alvo in aponta[atual]:
                    if alvo == inicio:
                        raise ValueError(f"a opção {inicio} fecha um ciclo de aparece_com: "
                                         f"{', '.join((*caminho, alvo))}")
                    if alvo not in vistos:
                        vistos.add(alvo)
                        pilha.append((alvo, (*caminho, alvo)))

    def _conferir_o_presente(self, opcao_id: str, valor: Any) -> None:
        """O ``@presente``: um nome, ou a lista deles, que a extensão publica em ``presentes``
        no ``acessorios.estado`` (por isso pede a permissão do estado)."""
        nomes = valor if isinstance(valor, list) else [valor]
        if not nomes or not all(isinstance(n, str) and n.strip() and len(n) <= 40
                                for n in nomes):
            raise ValueError(f"a opção {opcao_id} aparece com {PRESENTE_NO_ESTADO!r} valendo "
                             f"{valor!r}: um nome de até 40 letras, ou a lista deles")
        if not set(PERMISSOES_DO_ESTADO) & set(self.permissoes):
            raise ValueError(f"a opção {opcao_id} aparece com {PRESENTE_NO_ESTADO!r}, que pede a "
                             "permissão publicar:acessorios.estado ou ler:acessorios.gesto")

    @property
    def opcao_livre(self) -> Opcao | None:
        """A opção ``livre`` (o controle ao vivo da faixa de baixo), se o manifesto declara."""
        return next((o for o in self.opcoes if o.tipo == "livre"), None)

    def _conferir_a_opcao_do_css(self) -> None:
        """A opção ``css`` é a chave do CSS de quem usa: só uma, e só em extensão de tema."""
        css = [o.id for o in self.opcoes if o.tipo == "css"]
        if css and "tema" not in self.tipos:
            raise ValueError(f"a opção {css[0]} é de css, e só uma extensão de tema a tem")
        if len(css) > 1:
            raise ValueError("mais de uma opção de css")

    def _conferir_o_lado_e_as_opcoes_do_tema(self) -> None:
        """O bloco ``tema`` e as opções que ele lê: só a forma e o vínculo (``mods/tema.py``)."""
        conferir_o_bloco_e_as_opcoes(self.tema, self.opcoes, self.tipos)

    @property
    def opcao_do_css(self) -> Opcao | None:
        """A opção que liga o CSS de quem usa (a extensão de tema que o aceita), se declara."""
        return next((o for o in self.opcoes if o.tipo == "css"), None)

    @property
    def rede(self) -> str:
        """O alcance de rede pedido; sem a palavra, ``nenhuma``."""
        for p in self.permissoes:
            if p.startswith("rede:"):
                return p.split(":", 1)[1]
        return "nenhuma"

    def api_aceita(self, versao: int = API_DAS_MODIFICACOES) -> bool:
        return aceita_a_api(self.api, versao)


def _pedido_da_porta(faixa: str) -> str:
    return f"pede a porta {faixa}, e este Hefesto fala a {API_DAS_MODIFICACOES}"


def _frase_da_porta(nome: str, faixa: str) -> str:
    return f"«{nome}» {_pedido_da_porta(faixa)}."


def frase_da_api(manifesto: Manifesto) -> str:
    """A frase da recusa por versão de API, a mesma na linha de comando e na tela."""
    return _frase_da_porta(manifesto.nome, manifesto.api)


def _frase_do_esquema(exc: ValidationError) -> str:
    primeiro = exc.errors()[0]
    onde = ".".join(str(p) for p in primeiro.get("loc", ())) or "manifesto"
    if primeiro.get("type") == "extra_forbidden":
        return f"O {NOME_DO_MANIFESTO} tem o campo «{onde}», que este Hefesto não conhece."
    if primeiro.get("type") == "missing":
        return f"O {NOME_DO_MANIFESTO} não tem o campo «{onde}»."
    if primeiro.get("type") == "literal_error" and primeiro.get("loc", ())[:1] == ("tipos",):
        return (f"O {NOME_DO_MANIFESTO} declara o tipo «{primeiro.get('input')}», "
                f"que este Hefesto não tem: os tipos são {', '.join(TIPOS)}.")
    motivo = str(primeiro.get("msg", "")).removeprefix("Value error, ")
    return f"O {NOME_DO_MANIFESTO} tem «{onde}» inválido: {motivo}."


def ler_manifesto(pasta: Path, *, exigir_api: bool = True) -> Manifesto:
    """Lê e valida o manifesto da pasta; recusa com :class:`ManifestoRecusadoError`."""
    arquivo = pasta / NOME_DO_MANIFESTO
    try:
        bruto = json.loads(arquivo.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ManifestoRecusadoError(f"A pasta não tem o {NOME_DO_MANIFESTO}.") from exc
    except (OSError, UnicodeDecodeError) as exc:
        raise ManifestoRecusadoError(f"O {NOME_DO_MANIFESTO} não pôde ser lido.") from exc
    except json.JSONDecodeError as exc:
        raise ManifestoRecusadoError(
            f"O {NOME_DO_MANIFESTO} não é JSON válido (linha {exc.lineno})."
        ) from exc
    if not isinstance(bruto, dict):
        raise ManifestoRecusadoError(f"O {NOME_DO_MANIFESTO} precisa ser um objeto JSON.")
    try:
        if exigir_api:
            _recusar_o_hefesto_velho(bruto)
            _recusar_a_porta_nova(bruto)
        try:
            manifesto = Manifesto.model_validate(bruto)
        except ValidationError as exc:
            raise ManifestoRecusadoError(_frase_do_esquema(exc)) from exc
        if exigir_api and not manifesto.api_aceita():
            raise ManifestoRecusadoError(frase_da_api(manifesto),
                                         pedido=_pedido_da_porta(manifesto.api))
    except ManifestoRecusadoError as exc:
        exc.versao = _versao_do_bruto(bruto)
        raise
    if manifesto.pagina is not None:
        with contextlib.suppress(PaginaQueFaltaError):
            arquivo_da_pagina(pasta, manifesto.pagina)
    return manifesto


_PEDIDOS: dict[str, Any] = {"marca": None, "estilos": frozenset(), "modos": (), "receitas": ()}


def _marca_dos_pedidos(lg: Any, registro: dict[str, Any]) -> tuple[Any, ...]:
    def carimbo(arquivo: Path) -> tuple[int, int]:
        try:
            st = arquivo.stat()
        except OSError:
            return (0, 0)
        return (st.st_mtime_ns, st.st_size)

    return (str(lg.codigo), carimbo(lg.registro), *sorted(
        (e.id, e.ligada, carimbo(lg.codigo / e.id / NOME_DO_MANIFESTO))
        for e in registro.values()))


def _o_que_a_extensao_pede(pasta: Path) -> list[Manifesto]:
    """O manifesto que abre; o que não abre não roda (o supervisor a impede) e não pede nada."""
    try:
        return [ler_manifesto(pasta)]
    except ManifestoRecusadoError:
        return []


def _pedidos(lugares: Any) -> dict[str, Any]:
    from hefesto_dualsense4unix.mods import instalador

    lg = lugares or instalador.Lugares.do_xdg()
    try:
        registro = instalador.ler_registro(lg.registro)
    except instalador.InstalacaoRecusadaError:
        return {"estilos": frozenset(), "modos": (), "receitas": ()}
    marca = _marca_dos_pedidos(lg, registro)
    if _PEDIDOS["marca"] == marca:
        return _PEDIDOS
    instaladas = [(entrada, m) for entrada in sorted(registro.values(), key=lambda e: e.id)
                  for m in _o_que_a_extensao_pede(lg.codigo / entrada.id)]
    _trazer_os_estilos([m for _entrada, m in instaladas])
    lidos = [m for entrada, m in instaladas if entrada.ligada]
    _PEDIDOS.update(
        marca=marca,
        estilos=frozenset(e.chave for m in lidos for e in m.estilos),
        modos=tuple(
            {"valor": f"{PREFIXO_DO_MODO_DE_EXTENSAO}{m.id}", "rotulo": modo.rotulo,
             "dica": modo.dica, "abas": tuple(modo.abas)}
            for m in lidos for modo in m.modos_de_aba),
        receitas=tuple(r.linha(m.id) for m in lidos for r in m.receitas_de_ambiente),
    )
    return _PEDIDOS


def _trazer_os_estilos(manifestos: list[Manifesto]) -> None:
    """Os estilos e os moldes que as extensões instaladas declaram passam a valer no catálogo."""
    from hefesto_dualsense4unix.profiles import estilos_de_jogo, loader

    declarados = [e for m in manifestos for e in m.estilos]
    estilos_de_jogo.trazer(e.estilo() for e in declarados)
    loader.trazer_moldes(m for e in declarados if (m := e.molde()) is not None)


def estilos_pedidos(lugares: Any = None) -> frozenset[str]:
    """Os estilos que as extensões instaladas e ligadas pedem; a desligada não pede nada.

    Também põe no catálogo os estilos que toda extensão instalada declara (ligada ou não): é o
    que faz o perfil que guarda o estilo de uma extensão achá-lo com a extensão instalada.
    """
    return frozenset(_pedidos(lugares)["estilos"])


def receitas_pedidas(lugares: Any = None) -> tuple[dict[str, str], ...]:
    """As receitas de ambiente das extensões instaladas e ligadas, na forma da linha da tabela
    e com o id da extensão no id da receita; a desligada não traz nenhuma."""
    return tuple(dict(r) for r in _pedidos(lugares)["receitas"])


def modos_pedidos(lugares: Any = None) -> tuple[dict[str, Any], ...]:
    """Os modos de aba que as extensões instaladas e ligadas trazem, um por extensão, com o
    ``valor`` que o perfil guarda (o prefixo e o id); a desligada não traz nada."""
    return tuple(dict(m) for m in _pedidos(lugares)["modos"])


__all__ = [
    "ABAS_DO_MODO",
    "ACAO_DE_LIGAR",
    "ACOES_DA_JANELA",
    "ACOES_DO_APARELHO",
    "ALCANCES_DE_REDE",
    "ALCANCE_DOS_ATALHOS",
    "APARELHOS_DECLARADOS",
    "BOTOES_DO_POR_BOTAO",
    "CANAIS_DE_ESCRITA",
    "CORES_DA_EXTENSAO",
    "COR_HEXA",
    "FUNCOES_POR_PEDIDO",
    "ICONES_DA_ACAO",
    "ICONES_DA_EXTENSAO",
    "MODOS_DO_LIVRE",
    "NOME_DAS_ENTRADAS",
    "NOME_DA_FUNCAO",
    "NOME_DA_LUZ",
    "NOME_DO_MANIFESTO",
    "NOME_DO_MOVIMENTO",
    "PERMISSOES_DO_ESTADO",
    "PERMISSOES_FORA_DA_PORTA",
    "PERMISSOES_SIMPLES",
    "PORTAS_POR_LADO",
    "PREFIXO_DA_FONTE",
    "PREFIXO_DA_PORTA_DA_CASA",
    "PREFIXO_DA_PORTA_PARA_A_CASA",
    "PREFIXO_DOS_ATALHOS",
    "PREFIXO_DO_APARELHO",
    "PREFIXO_DO_COMANDO",
    "PREFIXO_DO_FIXADOR",
    "PREFIXO_DO_MODO_DE_EXTENSAO",
    "PRESENTE_NO_ESTADO",
    "PRIMEIRA_PORTA_DA_PONTE",
    "TIPOS",
    "TOPICOS_DE_LEITURA",
    "TOPICOS_DE_PUBLICACAO",
    "Acao",  # (noqa-acento)
    "AcoesDosAparelhos",
    "AparelhoDeclarado",
    "BarraDoAparelho",
    "EstiloDeclarado",
    "Manifesto",
    "ManifestoRecusadoError",
    "ModoDeAba",
    "Opcao",  # (noqa-acento)
    "Pagina",  # (noqa-acento)
    "PaginaQueFaltaError",
    "PortaDeclarada",
    "Portas",
    "Processo",
    "ReceitaDeAmbiente",
    "aceita_a_api",
    "aceitos_do_sim",
    "alcances_do_sim",
    "aparelhos_do_sim",
    "arquivo_da_pagina",
    "configuracao_do_lancador",
    "endereco_valido",
    "estilos_pedidos",
    "forma_valida",
    "frase_da_api",
    "frase_do_hefesto",
    "hefesto_aceita",
    "ler_manifesto",
    "modos_pedidos",
    "o_que_a_permissao_deixa",
    "passa_pela_porta",
    "pedidos_do_sim",
    "permissao_valida",
    "permissoes_novas",
    "receitas_pedidas",
    "tem_o_que_ajustar",
    "texto_da_pagina",
    "versao_do_hefesto",
]
