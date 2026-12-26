from __future__ import annotations

import contextlib
import json
import math
import re
import threading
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
    for letra in valor:
        if unicodedata.category(letra)[0] == "C" or letra in "\u2028\u2029":
            raise ValueError(f"o texto tem um caractere de controle (U+{ord(letra):04X})")
    return valor


Texto = Annotated[str, AfterValidator(_texto_de_uma_linha)]

NOME_DO_MANIFESTO = "hefesto-mod.json"
PASTA_DE_FABRICA = Path(__file__).resolve().parent / "de_fabrica"


def ids_de_fabrica() -> frozenset[str]:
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
    "conexao": (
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


_O_QUE_DEIXA: dict[str, str] = {
    "ler:estado": "Ler os botões, os eixos, os gatilhos e a bateria do controle do jogador 1.",
    "ler:botoes": "Saber quando um botão é apertado e solto.",
    "ler:entradas": "Ler os analógicos, os gatilhos e o touchpad de cada controle.",
    "ler:movimento": "Ler o giroscópio e o acelerômetro de cada controle.",
    "ler:luz": "Saber a cor que a barra de luz de cada controle mostra agora.",
    "ler:bateria": "Saber a carga da bateria.",
    "ler:conexao": "Saber quando um controle entra ou sai.",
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
        "Ler do jogo só os valores que a receita declara, como a vida, com a chave da memória "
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
    "pedir:acessivel": (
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
    "escrever:luz_do_mic": "Acender ou apagar a luz do microfone de um controle.",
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
    "gesto": "Receber o aperto de um gesto do PS escolhido na aba Navegação.",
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
MODOS_DO_LIVRE = ("soltar", "segurar", "repetir")
BOTOES_DO_BOTAO_ACAO = 12
ACOES_DA_EXTENSAO = 4
ENTRADAS_DO_ROTULO = 3
CHIPS_DA_ESCOLHA = 4
PAPEIS_DA_CURVA = ("inicio", "teto", "tempo", "curso")
LETRAS_DO_CHIP = 16
PALAVRAS_DA_MAO = ("Direita", "Esquerda")
APERTO_LONGO = "Aperto longo"
APERTO_CURTO = "Aperto curto"
GESTOS_DO_ATALHO = (APERTO_LONGO, APERTO_CURTO)


def botao_do_atalho(botao: object) -> bool:
    from hefesto_dualsense4unix.core import acoes_de_botao as ab

    return isinstance(botao, str) and botao in ab.BOTOES and botao not in (
        ab.EIXO_ESQUERDO, ab.EIXO_DIREITO)


TIPOS_QUE_A_LISTA_MOSTRA = ("ligado", "escolha", "cor", "deslizante", "numero", "endereco")


def acao_do_botao_acao(opcao: Any, token: object) -> bool:
    from hefesto_dualsense4unix.core import acessivel

    if not isinstance(token, str):
        return False
    if any(token in lista for _g, lista in acessivel.acoes_da_grade(opcao.acoes_da_extensao)):
        return True
    return bool(opcao.outra_tecla) and token.startswith("KEY_") and acessivel.acao_aceita(token)


def forma_valida(nome: object, passos: object) -> bool:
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
COR_DO_JOGADOR = "jogador"

PERMISSOES_DO_ESTADO = ("ler:acessorios.gesto", "publicar:acessorios.estado")
PRESENTE_NO_ESTADO = "@presente"
TOPICO_DA_MEMORIA_DO_JOGO = "jogo.memoria"
TOPICO_DA_IDENTIDADE_DO_JOGO = "jogo.identidade"

_NOME_DE_HOST = re.compile(r"^(?=.{1,253}\Z)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
                           r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*\Z")


def endereco_valido(texto: str) -> tuple[str, int] | None:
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


PREFIXO_DO_JOGO = "jogo:"
LOJA_DA_STEAM = "steam"
CHAVE_DE_JOGO = re.compile(
    r"^(?:steam_app_[0-9]{1,12}"
    r"|jogo:(?P<mod>[a-z0-9][a-z0-9_-]{0,31}):[A-Za-z0-9][A-Za-z0-9._-]{0,119})\Z")


def chave_do_jogo(mod_id: str, chave: str) -> str:
    alvo = f"{PREFIXO_DO_JOGO}{mod_id}:{chave}"
    achado = CHAVE_DE_JOGO.match(alvo)
    return alvo if achado and achado.group("mod") == mod_id else ""


def loja_da_chave(chave: str | None) -> str | None:
    achado = CHAVE_DE_JOGO.match(chave) if isinstance(chave, str) else None
    if achado is None:
        return None
    return achado.group("mod") or LOJA_DA_STEAM


_SPDX = re.compile(r"^[A-Za-z0-9.+-]+(?: (?:AND|OR|WITH) [A-Za-z0-9.+-]+)*\Z")
_CLAUSULA_DA_FAIXA = re.compile(r"^(>=|<=|==|>|<)?\s*([0-9]{1,6})\Z")


class ManifestoRecusadoError(ValueError):
    def __init__(self, frase: str, versao: str = "", pedido: str = "") -> None:
        super().__init__(frase)
        self.frase = frase
        self.versao = versao
        self.pedido = pedido


class PaginaQueFaltaError(ManifestoRecusadoError):
    ...


def _clausulas(faixa: str) -> list[tuple[str, int]]:
    saida: list[tuple[str, int]] = []
    for pedaco in faixa.split(","):
        casou = _CLAUSULA_DA_FAIXA.match(pedaco.strip())
        if casou is None:
            raise ValueError(f"faixa de api ilegível: {faixa!r}")
        saida.append((casou.group(1) or "==", int(casou.group(2))))
    return saida


def aceita_a_api(faixa: str, versao: int = API_DAS_MODIFICACOES) -> bool:
    contas = {
        ">=": versao.__ge__, "<=": versao.__le__, "==": versao.__eq__,
        ">": versao.__gt__, "<": versao.__lt__,
    }
    return all(contas[op](numero) for op, numero in _clausulas(faixa))


_VERSAO_DO_HEFESTO = re.compile(r"^\d{1,4}(?:\.\d{1,4}){0,3}\Z")
NOME_DA_EXTENSAO_SEM_NOME = "A extensão"


def _numeros_da_versao(texto: str) -> tuple[int, int, int, int] | None:
    if not _VERSAO_DO_HEFESTO.match(texto):
        return None
    partes = [int(x) for x in texto.split(".")]
    partes += [0] * (4 - len(partes))
    return partes[0], partes[1], partes[2], partes[3]


def versao_do_hefesto() -> str:
    from hefesto_dualsense4unix import __version__

    return str(__version__)


def hefesto_aceita(minima: str, atual: str | None = None) -> bool:
    pedida = _numeros_da_versao(minima)
    em_uso = _numeros_da_versao(atual if atual is not None else versao_do_hefesto())
    return pedida is None or em_uso is None or em_uso >= pedida


def pedido_do_hefesto(minima: str) -> str:
    return f"pede o Hefesto {minima} ou mais novo"


def frase_do_hefesto(nome: str, minima: str) -> str:
    return f"«{nome}» {pedido_do_hefesto(minima)}."


def _nome_do_bruto(bruto: dict[str, Any]) -> str:
    nome = bruto.get("nome")
    nome = " ".join(nome.split())[:60] if isinstance(nome, str) and nome.strip() else ""
    return nome or NOME_DA_EXTENSAO_SEM_NOME


def _recusar_o_hefesto_velho(bruto: dict[str, Any]) -> None:
    minima = bruto.get("hefesto")
    if not isinstance(minima, str) or hefesto_aceita(minima.strip()):
        return
    minima = minima.strip()[:20]
    raise ManifestoRecusadoError(frase_do_hefesto(_nome_do_bruto(bruto), minima),
                                 pedido=pedido_do_hefesto(minima))


def _recusar_a_porta_nova(bruto: dict[str, Any]) -> None:
    faixa = bruto.get("api")
    if not isinstance(faixa, str) or not all(
            _CLAUSULA_DA_FAIXA.match(parte.strip()) for parte in faixa.split(",")):
        return
    if not aceita_a_api(faixa):
        faixa = faixa.strip()[:40]
        raise ManifestoRecusadoError(_frase_da_porta(_nome_do_bruto(bruto), faixa),
                                     pedido=_pedido_da_porta(faixa))


def _versao_do_bruto(bruto: dict[str, Any]) -> str:
    versao = bruto.get("versao")
    if not isinstance(versao, str):
        return ""
    versao = versao.strip()
    return versao if 0 < len(versao) <= 40 and versao.isprintable() else ""


def permissao_valida(palavra: str) -> bool:
    return palavra in _O_QUE_DEIXA


FRASE_DO_ESTADO_SEM_APARELHO = "Mostrar na janela o que a extensão faz agora."


def o_que_a_permissao_deixa(palavra: str, manifesto: Manifesto | None = None) -> str:
    de_aparelho = {"conexoes", "aparelhos"}  # (noqa-acento)
    if palavra == "publicar:acessorios.estado" and manifesto is not None and not (
            manifesto.aparelhos or de_aparelho & set(manifesto.agora)):
        return FRASE_DO_ESTADO_SEM_APARELHO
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

PREFIXO_DO_APLICADOR = "aplicador:"

PREFIXO_DA_FONTE = "fonte:"

PREFIXO_DA_PASTA_DO_PROCESSO = "pasta-do-processo:"

PREFIXO_DOS_ATALHOS = "atalhos-dos-jogos:"

ALCANCE_DOS_ATALHOS = PREFIXO_DOS_ATALHOS + "menu"

_FRASE_DO_ALCANCE = {
    PREFIXO_DO_COMANDO: "Abrir fora da caixa: {0}.",
    PREFIXO_DA_PORTA_DA_CASA: "Alcançar a porta {1} deste computador.",
    PREFIXO_DA_PORTA_PARA_A_CASA: "Abrir a porta {1} aos programas deste computador.",
    PREFIXO_DO_FIXADOR: "Fixar o Proton dos jogos com: {0}.",
    PREFIXO_DO_APLICADOR: "Escrever no arquivo de configuração de cada jogo com: {0}.",
    PREFIXO_DA_FONTE: "Alcançar ~/{0}.",
    PREFIXO_DA_PASTA_DO_PROCESSO: "Ler e escrever em ~/{0}.",
    PREFIXO_DOS_ATALHOS: "Pôr no menu de aplicativos um atalho para cada jogo instalado.",
}


def aparelhos_do_sim(manifesto: Manifesto) -> list[str]:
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
    bruto = (manifesto.lancador or {}).get("configuracao")
    if (isinstance(bruto, list) and bruto
            and all(isinstance(x, str) and x.strip() for x in bruto)):
        return tuple(bruto)
    return ()


def tem_o_que_ajustar(manifesto: Manifesto) -> bool:
    return bool(manifesto.opcoes or manifesto.acoes or manifesto.agora or manifesto.parar_tudo
                or manifesto.aparelhos_acoes or manifesto.aparelhos_controles
                or manifesto.pagina or "tema" in manifesto.tipos)


def _fontes_do_sim(fontes: list[str]) -> list[str]:
    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import _fonte_na_home

    lar = Path.home()
    return [x for x in (_fonte_na_home(f, lar) for f in fontes) if x is not None]


def alcances_do_sim(manifesto: Manifesto) -> list[str]:
    lancador = manifesto.lancador or {}
    fixador = lancador.get("fixador")
    aplicador = lancador.get("aplicador")
    blocos = [b for b in (lancador.get("leitor"), fixador, lancador.get("configurador"), aplicador)
              if isinstance(b, dict)]
    portas = manifesto.portas or Portas()
    return [
        *(PREFIXO_DO_COMANDO + c for c in _textos(lancador.get("comandos"))),
        *([PREFIXO_DO_COMANDO + " ".join(configuracao_do_lancador(manifesto))]
          if configuracao_do_lancador(manifesto) else []),
        *(PREFIXO_DA_PORTA_DA_CASA + _porta(p) for p in portas.da_casa),
        *(PREFIXO_DA_PORTA_PARA_A_CASA + _porta(p) for p in portas.para_a_casa),
        *(prefixo + " ".join(x for x in b["executar"] if isinstance(x, str))
          for prefixo, b in ((PREFIXO_DO_FIXADOR, fixador), (PREFIXO_DO_APLICADOR, aplicador))
          if isinstance(b, dict) and isinstance(b.get("executar"), list)),
        *dict.fromkeys(PREFIXO_DA_FONTE + f for b in blocos
                       for f in _fontes_do_sim(_textos(b.get("fontes")))),
        *dict.fromkeys(PREFIXO_DA_PASTA_DO_PROCESSO + f for f in _fontes_do_sim(
            manifesto.processo.fontes if manifesto.processo is not None else [])),
        *([ALCANCE_DOS_ATALHOS] if lancador.get("atalhos_dos_jogos") is True else []),
    ]


PERMISSOES_FORA_DA_PORTA = (
    "bluetooth", "tema", "jogos", "aparelhos", "rede:nenhuma", "rede:maquina",
    "rede:local", "rede:internet")


def passa_pela_porta(manifesto: Manifesto) -> bool:
    return manifesto.processo is not None and any(
        p not in PERMISSOES_FORA_DA_PORTA for p in manifesto.permissoes)


def pedidos_do_sim(manifesto: Manifesto) -> list[str]:
    return [*manifesto.permissoes, *(PREFIXO_DO_APARELHO + a for a in aparelhos_do_sim(manifesto)),
            *alcances_do_sim(manifesto)]


def aceitos_do_sim(permissoes_aceitas: list[str], aparelhos_aceitos: list[str] | None,
                   alcances_aceitos: list[str] | None = None) -> list[str]:
    return [*permissoes_aceitas, *(PREFIXO_DO_APARELHO + a for a in aparelhos_aceitos or []),
            *(alcances_aceitos or [])]


def permissoes_novas(aceitas: list[str] | tuple[str, ...], pedidas: list[str]) -> list[str]:
    ja = set(aceitas)
    return [p for p in pedidas if p not in ja and p != "rede:nenhuma"]


class Processo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    executar: list[str] = Field(min_length=1)
    fontes: list[str] = Field(default_factory=list)

    @field_validator("executar")
    @classmethod
    def _dentro_da_pasta(cls, valor: list[str]) -> list[str]:
        return _comando_dentro_da_pasta(valor, "processo.executar")

    @field_validator("fontes")
    @classmethod
    def _fontes_da_home(cls, valor: list[str]) -> list[str]:
        from hefesto_dualsense4unix.integrations.censo_dos_lancadores import fontes_do_processo

        return list(fontes_do_processo(valor))


TIPOS_QUE_A_EXTENSAO_DIZ = frozenset({"ligado", "escolha", "cor", "deslizante", "numero"})


class PrepararDeNovo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    opcoes: list[str] = Field(default_factory=list, max_length=32)
    fontes: bool = False


def _comando_dentro_da_pasta(valor: list[str], campo: str) -> list[str]:
    primeiro = valor[0]
    if not primeiro.strip():
        raise ValueError(f"{campo} começa vazio")
    if primeiro.startswith("/") or ".." in Path(primeiro).parts:
        raise ValueError(f"{campo} aponta para fora da pasta da modificação")
    return valor


class Opcao(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    rotulo: Texto = Field(min_length=1, max_length=60)
    tipo: Literal[
        "escolha", "ligado", "numero", "cor", "deslizante", "jogos", "css", "endereco", "por_botao",
        "livre", "importar", "memoria", "nativo", "botao_acao", "atalho", "alvo", "curva",
    ]
    escolhas: list[str] = Field(default_factory=list)
    padrao: (str | bool | float | list[str] | dict[str, str] | dict[str, dict[str, str]]
             | dict[str, str | list[str]] | dict[str, list[list[float]]] | None) = None
    formas: dict[str, list[list[float]]] = Field(default_factory=dict)
    botoes: list[str] = Field(default_factory=list)
    minimo: float | None = None
    maximo: float | None = None
    passo: float | None = None
    grupo: Texto | None = Field(default=None, min_length=1, max_length=30)
    modos: bool = False
    aparece_com: dict[str, str | bool | list[str]] | None = None
    em_uso_com: dict[str, str | bool] | None = None
    dica: Texto | None = Field(default=None, min_length=1, max_length=120)
    unidade: str | None = Field(default=None, min_length=1, max_length=4)
    zero: str | None = Field(default=None, min_length=1, max_length=24)
    degraus: int | None = Field(default=None, ge=1, le=1000)
    formato: Literal["tema", "logo", "json", "arquivo"] | None = None
    herda: dict[str, dict[str, str | bool]] | None = None
    cartao: Texto | None = Field(default=None, min_length=1, max_length=30)
    canal: Literal["haptica", "vibracao", "gatilho", "luz", "leds", "som", "mira",
                   "microfone", "tela"] | None = None
    marca: str | None = Field(default=None, min_length=1, max_length=12)
    desligada: str | None = Field(default=None, min_length=1, max_length=FRASE_DA_ABA_DESLIGADA)
    acoes_da_extensao: list[str] = Field(default_factory=list, max_length=ACOES_DA_EXTENSAO)
    outra_tecla: bool = False
    conjuntos: str | None = None
    da_chave: str | None = None
    entradas: list[str] = Field(default_factory=list)
    entradas_juntas: bool = False
    forma: Literal["chips"] | None = None
    gestos: list[str] = Field(default_factory=list)
    so_o_longo: list[str] = Field(default_factory=list)
    so_os_marcados: bool = False
    mostra: str | None = None
    teto: str | None = None
    nunca_acima_de: str | None = None
    nunca_abaixo_de: str | None = None
    mostra_o_maximo: bool = False
    eixo: str | None = None
    inicio: str | None = None
    tempo: str | None = None
    curso: str | None = None
    ritmos: dict[str, dict[str, float]] = Field(default_factory=dict)
    lugar: Literal["topo"] | None = None
    _conjuntos: tuple[str, ...] = ()

    @model_validator(mode="before")
    @classmethod
    def _os_conjuntos_da_curva_sao_os_ritmos(cls, bruto: Any) -> Any:
        if isinstance(bruto, dict) and bruto.get("tipo") == "curva" and "conjuntos" in bruto:
            bruto = {k: v for k, v in bruto.items() if k != "conjuntos"} | {
                "ritmos": bruto["conjuntos"]}
        return bruto

    @property
    def escolhas_dos_conjuntos(self) -> tuple[str, ...]:
        return self._conjuntos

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
        for antiga, mapa in (valor or {}).items():
            if not _CHAVE_DE_LANCADOR.match(antiga) or not mapa:
                raise ValueError(f"herda: «{antiga}» precisa de um id e de ao menos um valor")
        return valor

    @field_validator("aparece_com", mode="before")
    @classmethod
    def _aparece_com_sem_conversao(cls, bruto: Any, info: ValidationInfo) -> Any:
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
            isinstance(self.padrao, str)
            and (COR_HEXA.match(self.padrao) or self.padrao == COR_DO_JOGADOR)
        ):
            raise ValueError(f"a opção {self.id} é de cor e o padrão não é #rrggbb nem "
                             f"{COR_DO_JOGADOR!r}")
        if self.tipo == "deslizante":
            self._conferir_o_deslizante()
        elif (self.minimo, self.maximo, self.passo) != (None, None, None):
            raise ValueError(f"a opção {self.id} não é deslizante e declara faixa ou passo")
        elif self.unidade is not None or self.zero is not None:
            raise ValueError(f"a opção {self.id} não é deslizante e declara unidade ou zero")
        elif self.degraus is not None:
            raise ValueError(f"a opção {self.id} não é deslizante e declara degraus")
        elif self.nunca_acima_de or self.nunca_abaixo_de or self.mostra_o_maximo:
            raise ValueError(f"a opção {self.id} não é deslizante e declara o par ou o máximo")
        if self.tipo == "memoria" and self.padrao is not None:
            raise ValueError(f"a opção {self.id} é a chave da memória do jogo e não tem padrão")
        if self.tipo == "nativo" and self.padrao is not None:
            raise ValueError(f"a opção {self.id} é a chave do jogo nativo e não tem padrão")
        if self.lugar is not None and self.tipo != "deslizante":
            raise ValueError(f"a opção {self.id}: só o deslizante mora no topo")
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
        elif self.tipo == "botao_acao":
            self._conferir_o_botao_acao()
        elif self.tipo == "atalho":
            self._conferir_o_atalho()
        elif self.formas or self.botoes or (isinstance(self.padrao, dict) and self.tipo != "livre"):
            raise ValueError(f"a opção {self.id} não é por_botao e declara formas ou botões")
        if self.tipo != "botao_acao" and (self.acoes_da_extensao or self.outra_tecla
                                          or self.conjuntos or self.da_chave):
            raise ValueError(f"a opção {self.id} não é botao_acao e declara ações ou conjuntos")
        self._conferir_as_entradas_e_a_forma()
        if self.tipo != "atalho" and (self.gestos or self.so_o_longo):
            raise ValueError(f"a opção {self.id} não é atalho e declara gestos")
        if self.tipo != "jogos" and (self.so_os_marcados or self.mostra):
            raise ValueError(f"a opção {self.id} não é de jogos e declara a lista dos marcados")
        if (self.tipo in ("alvo", "curva")) != (self.teto is not None):
            raise ValueError(f"a opção {self.id}: o teto é do alvo e da curva, que o declaram")
        if self.tipo == "curva":
            self._conferir_a_curva()
        elif self.eixo or self.inicio or self.tempo or self.curso or self.ritmos:
            raise ValueError(f"a opção {self.id} não é curva e declara o eixo ou os ritmos")
        if self.tipo == "alvo" and (self.grupo or self.padrao is not None or self.escolhas):
            raise ValueError(f"o alvo {self.id} mora na faixa de baixo, sem grupo nem valor")
        if self.aparece_com is not None:
            self._conferir_o_aparece_com()
        if self.em_uso_com is not None and (self.tipo != "importar" or len(self.em_uso_com) != 1
                                            or self.id in self.em_uso_com):
            raise ValueError(f"a opção {self.id}: o em_uso_com é do importar, com um par só "
                             "de outra opção")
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

    def _conferir_o_botao_acao(self) -> None:
        from hefesto_dualsense4unix.core import acessivel

        if self.formas or self.escolhas:
            raise ValueError(f"o botao_acao {self.id} não declara formas nem escolhas")
        if not 1 <= len(self.botoes) <= BOTOES_DO_BOTAO_ACAO or len(set(self.botoes)) != len(
                self.botoes) or any(b not in acessivel.BOTOES_DO_MAPA for b in self.botoes):
            raise ValueError(f"o botao_acao {self.id} lista de 1 a {BOTOES_DO_BOTAO_ACAO} botões "
                             "do mapa, sem repetir, sem os analógicos e sem o PS")
        fora = [t for t in self.acoes_da_extensao if t not in acessivel.ACOES]
        if fora or len(set(self.acoes_da_extensao)) != len(self.acoes_da_extensao):
            raise ValueError(f"o botao_acao {self.id} traz ação fora da lista fechada: "
                             f"{(fora or self.acoes_da_extensao)[0]}")
        if self.padrao is None:
            return
        mapas = (self.padrao.values() if self.conjuntos and isinstance(self.padrao, dict)
                 else [self.padrao])
        for mapa in mapas:
            if not isinstance(mapa, dict):
                raise ValueError(f"o padrão do botao_acao {self.id} é "
                                 + ("{conjunto: {botão: ação}}" if self.conjuntos
                                    else "{botão: ação}"))
            for botao, token in mapa.items():
                if botao not in self.botoes:
                    raise ValueError(f"o padrão do botao_acao {self.id} cita o botão {botao}, "
                                     "que a opção não lista")
                if not acao_do_botao_acao(self, token):
                    raise ValueError(f"o padrão do botao_acao {self.id} cita {token}, fora da "
                                     "lista fechada")

    def _conferir_a_curva(self) -> None:
        if not (self.eixo and self.inicio and self.tempo and self.curso):
            raise ValueError(f"a curva {self.id} declara o eixo, o inicio, o tempo e o curso")
        if self.padrao is not None or self.escolhas or self.formas or self.botoes:
            raise ValueError(f"a curva {self.id} não guarda valor: sem padrão nem escolhas")
        if len(self.ritmos) > CHIPS_DA_ESCOLHA or any(
                not 1 <= len(n) <= LETRAS_DO_CHIP for n in self.ritmos):
            raise ValueError(f"a curva {self.id} tem até {CHIPS_DA_ESCOLHA} ritmos de até "
                             f"{LETRAS_DO_CHIP} letras")

    def _conferir_o_atalho(self) -> None:
        from hefesto_dualsense4unix.core import acoes_de_botao as ab

        if self.formas or self.escolhas or self.botoes:
            raise ValueError(f"o atalho {self.id} não declara formas, escolhas nem botões")
        if not 1 <= len(self.gestos) <= len(GESTOS_DO_ATALHO) or any(
                g not in GESTOS_DO_ATALHO for g in self.gestos) or len(set(self.gestos)) != len(
                self.gestos):
            raise ValueError(f"o atalho {self.id} declara gestos de "
                             + " e ".join(GESTOS_DO_ATALHO))
        if any(b not in ab.BOTOES for b in self.so_o_longo):
            raise ValueError(f"o atalho {self.id} cita em so_o_longo um botão que não existe")
        if self.padrao is None:
            return
        botoes = self.padrao.get("botoes") if isinstance(self.padrao, dict) else None
        gesto = self.padrao.get("gesto") if isinstance(self.padrao, dict) else None
        if not isinstance(botoes, list) or len(botoes) != 1 or not botao_do_atalho(botoes[0]):
            raise ValueError(f"o padrão do atalho {self.id} grava um botão do controle")
        if gesto not in self.gestos:
            raise ValueError(f"o padrão do atalho {self.id} pede um dos gestos declarados")
        if gesto != APERTO_LONGO and botoes[0] in self.botoes_so_do_longo:
            raise ValueError(f"o padrão do atalho {self.id}: o {botoes[0]} só aceita o "
                             f"{APERTO_LONGO.lower()}")

    @property
    def botoes_so_do_longo(self) -> frozenset[str]:
        return frozenset({*self.so_o_longo, "ps"})

    def _conferir_as_entradas_e_a_forma(self) -> None:
        from hefesto_dualsense4unix.core.acoes_de_botao import BOTOES

        if self.entradas and (len(self.entradas) > ENTRADAS_DO_ROTULO
                              or len(set(self.entradas)) != len(self.entradas)
                              or any(b not in BOTOES for b in self.entradas)):
            raise ValueError(f"a opção {self.id} pede de 1 a {ENTRADAS_DO_ROTULO} entradas, "
                             "botões do controle sem repetir")
        if self.entradas_juntas and len(self.entradas) < 2:
            raise ValueError(f"a opção {self.id} junta entradas e não lista duas")
        if self.forma is not None and (self.tipo != "escolha"
                                       or len(self.escolhas) > CHIPS_DA_ESCOLHA
                                       or any(len(e) > LETRAS_DO_CHIP for e in self.escolhas)):
            raise ValueError(f"a opção {self.id} em chips é uma escolha de até "
                             f"{CHIPS_DA_ESCOLHA} escolhas de até {LETRAS_DO_CHIP} letras")

    def _conferir_o_aparece_com(self) -> None:
        assert self.aparece_com is not None
        if not self.aparece_com:
            raise ValueError(f"o aparece_com de {self.id} está vazio")
        if self.id in self.aparece_com:
            raise ValueError(f"a opção {self.id} aparece consigo mesma")
        if self.tipo == "livre":
            raise ValueError(f"o livre {self.id} mora na faixa de baixo e não declara aparece_com")

    def fora_de_uso(self, valores: dict[str, Any]) -> bool:
        return any(valores.get(alvo) != valor for alvo, valor in (self.em_uso_com or {}).items())

    def _conferir_o_livre(self) -> None:
        if self.escolhas:
            raise ValueError(f"o livre {self.id} não lista escolhas")
        if self.padrao is None:
            return
        if not isinstance(self.padrao, dict) or len(self.padrao) > FORMAS_POR_OPCAO or not all(
                forma_valida(n, f) for n, f in self.padrao.items()):
            raise ValueError(f"o padrão do livre {self.id} é {{nome: [[força 0..1, segundos]]}}")

    @property
    def botoes_da_janela(self) -> tuple[str, ...]:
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
        if self.id in (self.nunca_acima_de, self.nunca_abaixo_de):
            raise ValueError(f"o deslizante {self.id} faz par consigo mesmo")
        if self.nunca_acima_de and self.nunca_acima_de == self.nunca_abaixo_de:
            raise ValueError(f"o deslizante {self.id} fica acima e abaixo do mesmo par")

    def _conferir_os_jogos(self) -> None:
        if self.padrao is None:
            return
        if not isinstance(self.padrao, list) or not all(
            isinstance(x, str) and CHAVE_DE_JOGO.match(x) for x in self.padrao
        ):
            raise ValueError(f"o padrão da opção {self.id} é uma lista de chaves de jogo")


class Acao(BaseModel):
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
        return (not isinstance(valor, bool) and isinstance(valor, (int, float))
                and math.isfinite(valor) and self.minimo <= valor <= self.maximo)


class AcoesDosAparelhos(BaseModel):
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
        return (*(a.id for a in self.acoes), *((self.barra.id,) if self.barra else ()))


class ControlesDosAparelhos(BaseModel):
    model_config = ConfigDict(extra="forbid")

    grupo: Texto = Field(min_length=1, max_length=30)


class LigaDaConexao(BaseModel):
    model_config = ConfigDict(extra="forbid")

    liga: str = Field(min_length=1, max_length=40)
    escolha: str | None = Field(default=None, min_length=1, max_length=40)


CONEXOES_DA_JANELA = 8

SUFIXOS_DA_PAGINA = (".html", ".htm")
ROTULO_DA_PAGINA = 40
ALTURA_DA_PAGINA = (80, 720)
TETO_DO_ARQUIVO_DA_PAGINA = 1_048_576


class Pagina(BaseModel):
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
    alvo = arquivo_da_pagina(pasta, pagina)
    try:
        return alvo.read_bytes().decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ManifestoRecusadoError("A página da extensão não é HTML em UTF-8.") from exc
    except OSError as exc:
        raise ManifestoRecusadoError("A página da extensão não pôde ser lida.") from exc

ROTULO_DO_GESTO = 30
_MARCACAO = frozenset("<>")


class GestoDaExtensao(BaseModel):

    model_config = ConfigDict(extra="forbid")

    rotulo: Texto = Field(min_length=1, max_length=ROTULO_DO_GESTO)

    @field_validator("rotulo")
    @classmethod
    def _curto_e_sem_marcacao(cls, valor: str) -> str:
        if not valor.isprintable() or not valor.strip():
            raise ValueError("gesto: o rótulo é uma linha de texto")
        if _MARCACAO & set(valor):
            raise ValueError("gesto: o rótulo não leva marcação (< ou >)")
        return valor.strip()


ROTULO_DO_MODO_DE_ABA = 20
DICA_DO_MODO_DE_ABA = 120
PREFIXO_DO_MODO_DE_EXTENSAO = "extensao:"


class ModoDeAba(BaseModel):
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
    chaves_antigas: list[str] = Field(default_factory=list, max_length=8)

    @field_validator("chave")
    @classmethod
    def _chave_fora_do_catalogo(cls, valor: str) -> str:
        from hefesto_dualsense4unix.profiles.estilos_de_jogo import (
            ESTILOS,
            SAIU_DO_CATALOGO,
            VIROU_SEM_ESTILO,
        )

        if not _CHAVE_DE_LANCADOR.match(valor):
            raise ValueError("estilos: chave fora da forma: minúsculas, dígitos, - e _, até 32")
        if valor in {e.chave for e in ESTILOS} or (
                valor in SAIU_DO_CATALOGO or valor in VIROU_SEM_ESTILO):
            raise ValueError(f"estilos: «{valor}» já é um estilo do Hefesto")
        return valor

    @field_validator("chaves_antigas")
    @classmethod
    def _antigas_fora_do_catalogo(cls, valor: list[str]) -> list[str]:
        for antiga in valor:
            cls._chave_fora_do_catalogo(antiga)
        if len(set(valor)) != len(valor):
            raise ValueError("estilos: chave antiga repetida")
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

        if self.chave in self.chaves_antigas:
            raise ValueError("estilos: a chave antiga é a própria chave")
        as_quatro(self.estilo())
        return self

    def estilo(self) -> Any:
        from hefesto_dualsense4unix.profiles.estilos_de_jogo import trazido

        return trazido(self.chave, self.rotulo, cor=self.cor, brilho=self.brilho,
                       gatilho=self.gatilho, vibracao=self.vibracao, porque=self.porque,
                       sem_timbre=self.sem_timbre, pulso=self.pulso,
                       chaves_antigas=tuple(self.chaves_antigas))

    def molde(self) -> Any:
        from hefesto_dualsense4unix.profiles.loader import MoldeDePerfil

        if self.botoes is None:
            return None
        return MoldeDePerfil(self.chave, self.rotulo, dict(self.botoes),
                             so_com_o_estilo=self.chave)


SINAIS_DA_RECEITA = 8


class ReceitaDeAmbiente(BaseModel):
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
        return {"id": f"{dono}:{self.id}" if dono else self.id, "sinais": "|".join(self.sinais),
                "variavel": self.variavel, "valor": self.valor, "peca": self.peca}


PORTAS_POR_LADO = 8

PRIMEIRA_PORTA_DA_PONTE = 1024


class PortaDeclarada(BaseModel):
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
    preparar_de_novo: PrepararDeNovo | None = None
    permissoes: list[str] = Field(default_factory=list)
    opcoes: list[Opcao] = Field(default_factory=list)
    agora: list[
        Literal["nivel", "perfil", "aparelhos", "conexoes", "linhas",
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
    gesto: GestoDaExtensao | None = None
    mao: str | None = None
    agora_em: Literal["coluna", "faixa"] | None = None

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

    @field_validator("permissoes")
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
        chaves = [c for e in valor for c in (e.chave, *e.chaves_antigas)]
        if len(set(chaves)) != len(chaves) or len({e.rotulo for e in valor}) != len(valor):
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
        self._conferir_o_gesto()
        self._conferir_a_chave()
        self._conferir_as_ligas()
        self._conferir_o_aparece_com()
        self._conferir_o_em_uso_com()
        self._conferir_a_memoria()
        self._conferir_o_lado_e_as_opcoes_do_tema()
        self._conferir_a_opcao_do_css()
        self._conferir_a_mao_e_os_botoes()
        self._conferir_o_alvo()
        self._conferir_os_pares()
        self._conferir_as_curvas()
        self._conferir_o_preparar_de_novo()
        return self

    def _conferir_o_preparar_de_novo(self) -> None:
        de_novo = self.preparar_de_novo
        if de_novo is None:
            return
        if self.preparar is None:
            raise ValueError("preparar_de_novo pede o preparar: é ele que roda de novo")
        if not de_novo.opcoes and not de_novo.fontes:
            raise ValueError("preparar_de_novo não diz quando: falta opções ou fontes")
        if len(set(de_novo.opcoes)) != len(de_novo.opcoes):
            raise ValueError("preparar_de_novo: opção repetida")
        por_id = {o.id: o for o in self.opcoes}
        for ident in de_novo.opcoes:
            opcao = por_id.get(ident)
            if opcao is None:
                raise ValueError(f"preparar_de_novo: a opção {ident!r} não existe")
            if ident == self.chave or opcao.tipo not in TIPOS_QUE_A_EXTENSAO_DIZ:
                raise ValueError(f"preparar_de_novo: a opção {ident!r} é a chave ou de tipo fora "
                                 f"da lista: {', '.join(sorted(TIPOS_QUE_A_EXTENSAO_DIZ))}")
        if de_novo.fontes and not self.fontes_do_leitor():
            raise ValueError("preparar_de_novo: fontes pede as fontes do lancador.leitor")

    def fontes_do_leitor(self) -> list[str]:
        leitor = (self.lancador or {}).get("leitor")
        return _textos(leitor.get("fontes")) if isinstance(leitor, dict) else []

    def prepara_de_novo_com(self, opcao_id: str) -> bool:
        return self.preparar_de_novo is not None and opcao_id in self.preparar_de_novo.opcoes

    def _conferir_as_curvas(self) -> None:
        por_id = {o.id: o for o in self.opcoes}
        for curva in (o for o in self.opcoes if o.tipo == "curva"):
            eixo = por_id.get(curva.eixo or "")
            if eixo is None or eixo.tipo != "escolha" or len(eixo.escolhas) != 2:
                raise ValueError(f"a curva {curva.id}: o eixo {curva.eixo!r} não é uma escolha "
                                 "de duas daqui")
            movidas = {p: por_id.get(getattr(curva, p) or "") for p in PAPEIS_DA_CURVA}
            torta = next((p for p, o in movidas.items() if o is None or o.tipo != "deslizante"),
                         None)
            if torta is not None:
                raise ValueError(f"a curva {curva.id}: o {torta} {getattr(curva, torta)!r} não é "
                                 "um deslizante daqui")
            if (curva.inicio, curva.teto) not in self.pares_dos_deslizantes:
                raise ValueError(f"a curva {curva.id}: o inicio e o teto não são um par que não "
                                 "se cruza (nunca_acima_de)")
            ids = {getattr(curva, p): o for p, o in movidas.items()}
            for nome, ritmo in curva.ritmos.items():
                for ident, numero in ritmo.items():
                    o = ids.get(ident)
                    if o is None or o.minimo is None or o.maximo is None or not (
                            o.minimo <= numero <= o.maximo):
                        raise ValueError(f"a curva {curva.id}: o ritmo {nome!r} dá {numero:g} a "
                                         f"{ident!r}, fora da faixa ou fora da curva")
                if ritmo.get(curva.inicio or "", 0) > ritmo.get(curva.teto or "", float("inf")):
                    raise ValueError(f"a curva {curva.id}: o ritmo {nome!r} cruza o par")

    @property
    def pares_dos_deslizantes(self) -> tuple[tuple[str, str], ...]:
        pares = [(o.id, o.nunca_acima_de) for o in self.opcoes if o.nunca_acima_de]
        pares += [(o.nunca_abaixo_de, o.id) for o in self.opcoes if o.nunca_abaixo_de]
        return tuple(dict.fromkeys(pares))

    def _conferir_os_pares(self) -> None:
        por_id = {o.id: o for o in self.opcoes}
        for opcao in self.opcoes:
            for campo in ("nunca_acima_de", "nunca_abaixo_de"):
                outro = getattr(opcao, campo)
                if outro and getattr(por_id.get(outro), "tipo", None) != "deslizante":
                    raise ValueError(f"o deslizante {opcao.id}: {campo} aponta para {outro!r}, "
                                     "que não é um deslizante daqui")
        for baixo, alto in self.pares_dos_deslizantes:
            de_baixo, de_cima = por_id[baixo].padrao, por_id[alto].padrao
            if isinstance(de_baixo, (int, float)) and isinstance(de_cima, (int, float)) and (
                    de_baixo > de_cima):
                raise ValueError(f"o deslizante {baixo}: o padrão já passa do de {alto}")

    def _conferir_o_alvo(self) -> None:
        alvos = [o for o in self.opcoes if o.tipo == "alvo"]
        if not alvos:
            return
        if len(alvos) > 1 or self.opcao_livre is not None:
            raise ValueError("a faixa de baixo tem um alvo só, e nunca junto do livre")
        teto = next((o for o in self.opcoes if o.id == alvos[0].teto), None)
        if teto is None or teto.tipo != "deslizante":
            raise ValueError(f"o teto do alvo {alvos[0].id} não é um deslizante daqui")

    @property
    def opcao_do_alvo(self) -> Opcao | None:
        return next((o for o in self.opcoes if o.tipo == "alvo"), None)

    def _conferir_a_mao_e_os_botoes(self) -> None:
        por_id = {o.id: o for o in self.opcoes}
        if self.mao is not None:
            mao = por_id.get(self.mao)
            if mao is None or mao.tipo != "escolha" or set(mao.escolhas) != set(PALAVRAS_DA_MAO):
                campo = "mao"  # (noqa-acento)
                raise ValueError(f"{campo} aponta para {self.mao!r}, que não é uma escolha entre "
                                 + " e ".join(PALAVRAS_DA_MAO))
        for opcao in self.opcoes:
            if opcao.conjuntos is not None:
                dona = por_id.get(opcao.conjuntos)
                if dona is None or dona.tipo != "escolha":
                    raise ValueError(f"o botao_acao {opcao.id}: conjuntos aponta para "
                                     f"{opcao.conjuntos!r}, que não é uma escolha daqui")
                pedido = opcao.padrao if isinstance(opcao.padrao, dict) else {}
                fora = [c for c in pedido if c not in dona.escolhas]
                if fora:
                    raise ValueError(f"o botao_acao {opcao.id}: o conjunto {fora[0]!r} não é "
                                     f"escolha de {opcao.conjuntos!r}")
                opcao._conjuntos = tuple(dona.escolhas)
            if opcao.mostra is not None:
                mostrada = por_id.get(opcao.mostra)
                if mostrada is None or mostrada.tipo not in TIPOS_QUE_A_LISTA_MOSTRA or (
                        mostrada.id == self.chave):
                    raise ValueError(f"a opção {opcao.id}: mostra aponta para {opcao.mostra!r}, "
                                     "que não é uma opção daqui que vale por jogo")
            if opcao.da_chave is not None:
                chave = por_id.get(opcao.da_chave)
                if chave is None or chave.tipo != "ligado" or chave.id == self.chave:
                    raise ValueError(f"o botao_acao {opcao.id}: da_chave aponta para "
                                     f"{opcao.da_chave!r}, que não é uma opção ligado daqui")

    def _conferir_as_acoes_e_o_livre(self) -> None:
        livres = [o.id for o in self.opcoes if o.tipo == "livre"]
        pedem = [nome for nome, tem in (("acoes", bool(self.acoes)),
                                        ("aparelhos_acoes", self.aparelhos_acoes is not None),
                                        ("aparelhos_controles",
                                         self.aparelhos_controles is not None),
                                        ("o livre", bool(livres))) if tem]
        if pedem and not set(PERMISSOES_DO_ESTADO) & set(self.permissoes):
            raise ValueError(f"{pedem[0]} pede a permissão publicar:acessorios.estado")
        if len(livres) > 1:
            raise ValueError("mais de uma opção livre")
        if len({a.id for a in self.acoes}) != len(self.acoes):
            raise ValueError("ação repetida em `acoes`")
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

    def _conferir_o_gesto(self) -> None:
        pede = "gesto" in self.permissoes
        if self.gesto is not None and not pede:
            raise ValueError("o gesto pede a permissão gesto")
        if pede and self.gesto is None:
            raise ValueError("a permissão gesto pede o bloco gesto, com o rótulo")
        if self.gesto is not None and self.processo is None:
            raise ValueError("o gesto chega pela porta e pede o bloco processo")

    def _conferir_a_chave(self) -> None:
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
        if not self.conexoes:
            return
        if "conexoes" not in self.agora:
            raise ValueError("`conexoes` pede o pedaço `conexoes` em `agora`")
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
        return next((o for o in self.opcoes if o.id == self.chave), None) if self.chave else None

    def _conferir_a_memoria(self) -> None:
        memorias = [o.id for o in self.opcoes if o.tipo == "memoria"]
        if len(memorias) > 1:
            raise ValueError("mais de uma opção de memória")
        if memorias and f"ler:{TOPICO_DA_MEMORIA_DO_JOGO}" not in self.permissoes:
            raise ValueError(f"a opção {memorias[0]} pede a permissão "
                             f"ler:{TOPICO_DA_MEMORIA_DO_JOGO}")
        nativos = [o.id for o in self.opcoes if o.tipo == "nativo"]
        if len(nativos) > 1:
            raise ValueError("mais de uma chave do jogo nativo")
        if nativos and f"ler:{TOPICO_DA_IDENTIDADE_DO_JOGO}" not in self.permissoes:
            raise ValueError(f"a opção {nativos[0]} pede a permissão "
                             f"ler:{TOPICO_DA_IDENTIDADE_DO_JOGO}")
        if sum(o.lugar is not None for o in self.opcoes) > 1:
            raise ValueError("mais de uma opção no topo")

    def _conferir_o_aparece_com(self) -> None:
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

    def _conferir_o_em_uso_com(self) -> None:
        por_id = {o.id: o for o in self.opcoes}
        for opcao in self.opcoes:
            for alvo, valor in (opcao.em_uso_com or {}).items():
                outra = por_id.get(alvo)
                if not (outra is not None and (
                        (outra.tipo == "escolha" and valor in outra.escolhas)
                        or (outra.tipo == "ligado" and isinstance(valor, bool)))):
                    raise ValueError(f"a opção {opcao.id} está em uso com {alvo!r} valendo "
                                     f"{valor!r}, que não é escolha nem ligado dela")

    def _conferir_o_presente(self, opcao_id: str, valor: Any) -> None:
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
        return next((o for o in self.opcoes if o.tipo == "livre"), None)

    def _conferir_a_opcao_do_css(self) -> None:
        css = [o.id for o in self.opcoes if o.tipo == "css"]
        if css and "tema" not in self.tipos:
            raise ValueError(f"a opção {css[0]} é de css, e só uma extensão de tema a tem")
        if len(css) > 1:
            raise ValueError("mais de uma opção de css")

    def _conferir_o_lado_e_as_opcoes_do_tema(self) -> None:
        conferir_o_bloco_e_as_opcoes(self.tema, self.opcoes, self.tipos)

    @property
    def opcao_do_css(self) -> Opcao | None:
        return next((o for o in self.opcoes if o.tipo == "css"), None)

    @property
    def rede(self) -> str:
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


_VEZ_DOS_PEDIDOS = threading.RLock()
_PEDIDOS: dict[str, Any] = {"marca": None, "estilos": frozenset(), "modos": (), "receitas": (),
                            "gestos": (), "com_pilula": frozenset()}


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
    try:
        return [ler_manifesto(pasta)]
    except ManifestoRecusadoError:
        return []


def _pedidos(lugares: Any) -> dict[str, Any]:
    with _VEZ_DOS_PEDIDOS:
        return _pedidos_na_vez(lugares)


def _pedidos_na_vez(lugares: Any) -> dict[str, Any]:
    from hefesto_dualsense4unix.mods import instalador

    lg = lugares or instalador.Lugares.do_xdg()
    try:
        registro = instalador.ler_registro(lg.registro)
    except instalador.InstalacaoRecusadaError:
        return {"estilos": frozenset(), "modos": (), "receitas": (), "gestos": (),
                "com_pilula": _PEDIDOS["com_pilula"]}
    marca = _marca_dos_pedidos(lg, registro)
    if _PEDIDOS["marca"] == marca:
        return _PEDIDOS
    instaladas = [(entrada, m) for entrada in sorted(registro.values(), key=lambda e: e.id)
                  for m in _o_que_a_extensao_pede(lg.codigo / entrada.id)]
    _trazer_os_estilos([m for _entrada, m in instaladas])
    pares = [(entrada, m) for entrada, m in instaladas if entrada.ligada]
    lidos = [m for _entrada, m in pares]
    _PEDIDOS.update(
        marca=marca,
        estilos=frozenset(e.chave for m in lidos for e in m.estilos),
        modos=tuple(
            {"valor": f"{PREFIXO_DO_MODO_DE_EXTENSAO}{m.id}", "rotulo": modo.rotulo,
             "dica": modo.dica, "abas": tuple(modo.abas)}
            for m in lidos for modo in m.modos_de_aba),
        com_pilula=frozenset(m.id for _entrada, m in instaladas if m.modos_de_aba),
        receitas=tuple(r.linha(m.id) for m in lidos for r in m.receitas_de_ambiente),
        gestos=tuple(
            {"mod": m.id, "nome": m.nome, "rotulo": m.gesto.rotulo}
            for entrada, m in pares
            if m.gesto is not None and "gesto" in entrada.permissoes_aceitas),
    )
    return _PEDIDOS


def _trazer_os_estilos(manifestos: list[Manifesto]) -> None:
    from hefesto_dualsense4unix.profiles import estilos_de_jogo, loader

    declarados = [e for m in manifestos for e in m.estilos]
    estilos_de_jogo.trazer(e.estilo() for e in declarados)
    loader.trazer_moldes(m for e in declarados if (m := e.molde()) is not None)


def estilos_pedidos(lugares: Any = None) -> frozenset[str]:
    return frozenset(_pedidos(lugares)["estilos"])


def receitas_pedidas(lugares: Any = None) -> tuple[dict[str, str], ...]:
    return tuple(dict(r) for r in _pedidos(lugares)["receitas"])


def gestos_das_extensoes(lugares: Any = None) -> tuple[dict[str, str], ...]:
    return tuple(dict(g) for g in _pedidos(lugares)["gestos"])


def modos_pedidos(lugares: Any = None) -> tuple[dict[str, Any], ...]:
    return tuple(dict(m) for m in _pedidos(lugares)["modos"])


def extensoes_com_pilula(lugares: Any = None) -> frozenset[str]:
    return frozenset(_pedidos(lugares)["com_pilula"])


__all__ = [
    "ACAO_DE_LIGAR",
    "ACOES_DA_JANELA",
    "ACOES_DO_APARELHO",
    "ALCANCE_DOS_ATALHOS",
    "APARELHOS_DECLARADOS",
    "BOTOES_DO_POR_BOTAO",
    "CORES_DA_EXTENSAO",
    "COR_DO_JOGADOR",
    "COR_HEXA",
    "FUNCOES_POR_PEDIDO",
    "ICONES_DA_EXTENSAO",
    "MODOS_DO_LIVRE",
    "NOME_DAS_ENTRADAS",
    "NOME_DA_FUNCAO",
    "NOME_DA_LUZ",
    "NOME_DO_MANIFESTO",
    "NOME_DO_MOVIMENTO",
    "PERMISSOES_DO_ESTADO",
    "PERMISSOES_FORA_DA_PORTA",
    "PORTAS_POR_LADO",
    "PREFIXO_DA_FONTE",
    "PREFIXO_DA_PASTA_DO_PROCESSO",
    "PREFIXO_DA_PORTA_DA_CASA",
    "PREFIXO_DA_PORTA_PARA_A_CASA",
    "PREFIXO_DOS_ATALHOS",
    "PREFIXO_DO_APARELHO",
    "PREFIXO_DO_APLICADOR",
    "PREFIXO_DO_COMANDO",
    "PREFIXO_DO_FIXADOR",
    "PREFIXO_DO_MODO_DE_EXTENSAO",
    "PRESENTE_NO_ESTADO",
    "PRIMEIRA_PORTA_DA_PONTE",
    "ROTULO_DO_GESTO",
    "TIPOS",
    "TOPICOS_DE_LEITURA",
    "TOPICOS_DE_PUBLICACAO",
    "Acao",
    "AcoesDosAparelhos",
    "AparelhoDeclarado",
    "BarraDoAparelho",
    "EstiloDeclarado",
    "GestoDaExtensao",
    "Manifesto",
    "ManifestoRecusadoError",
    "ModoDeAba",
    "Opcao",
    "Pagina",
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
    "chave_do_jogo",
    "configuracao_do_lancador",
    "endereco_valido",
    "estilos_pedidos",
    "extensoes_com_pilula",
    "forma_valida",
    "frase_da_api",
    "frase_do_hefesto",
    "gestos_das_extensoes",
    "hefesto_aceita",
    "ler_manifesto",
    "loja_da_chave",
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
