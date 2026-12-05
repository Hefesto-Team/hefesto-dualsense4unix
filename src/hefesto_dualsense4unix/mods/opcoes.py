"""Os valores das opções da modificação, em ``<config>/mods/<id>/opcoes.json`` (a caixa só lê).

Ler nunca levanta: o valor que o manifesto não aceita cai no padrão. As formas gravadas no ``livre``
valem nos ``por_botao`` da MESMA extensão e na escolha dos efeitos; o botão cuja forma saiu volta ao
padrão, sem levar os outros. O valor por jogo mora em ``por-jogo.json`` e vale sobre o padrão com o
jogo em cena; o que vale agora (``em-cena``) vai ao arquivo de ``HEFESTO_MOD_OPCOES``.
"""
from __future__ import annotations

import contextlib
import json
from collections.abc import Collection, Iterable, Sequence
from pathlib import Path
from typing import Any

from hefesto_dualsense4unix.mods.instalador import (
    InstalacaoRecusadaError,
    Lugares,
    gravar_na_caixa,
    manifesto_instalado,
    pasta_da_pessoa,
)
from hefesto_dualsense4unix.mods.leitura_da_caixa import dizer_a_recusa, ler_da_caixa, ler_ou_vazio
from hefesto_dualsense4unix.mods.manifesto import (
    CHAVE_DE_JOGO,
    COR_HEXA,
    MODOS_DO_LIVRE,
    PRESENTE_NO_ESTADO,
    Manifesto,
    Opcao,
    endereco_valido,
    forma_valida,
)
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

NOME_DO_ARQUIVO = "opcoes.json"
NOME_POR_JOGO = "por-jogo.json"
NOME_EM_CENA = "em-cena"
NOME_DO_QUE_VALE = "opcoes-de-agora.json"
TIPOS_POR_JOGO = frozenset({"ligado", "escolha", "cor", "deslizante", "numero", "endereco"})
TETO_DO_ARQUIVO = 1024 * 1024
PROFUNDIDADE_MAXIMA = 32

Formas = dict[str, list[list[float]]]
Valor = str | bool | float | list[str] | dict[str, str] | Formas


def caminho(mod_id: str, lugares: Lugares) -> Path:
    return pasta_da_pessoa(mod_id, lugares) / NOME_DO_ARQUIVO


def caminho_por_jogo(mod_id: str, lugares: Lugares) -> Path:
    return pasta_da_pessoa(mod_id, lugares) / NOME_POR_JOGO


def caminho_do_em_cena(mod_id: str, lugares: Lugares) -> Path:
    return pasta_da_pessoa(mod_id, lugares) / NOME_EM_CENA


def vale_por_jogo(manifesto: Manifesto, opcao: Opcao) -> bool:
    """A opção que pode ter valor próprio por jogo: as de valor simples, nunca a chave da
    extensão, a lista de jogos, a memória, o CSS, o importado nem as formas do ``livre``."""
    return opcao.tipo in TIPOS_POR_JOGO and opcao.id != manifesto.chave


def caminho_do_que_vale(mod_id: str, lugares: Lugares) -> Path:
    return pasta_da_pessoa(mod_id, lugares) / NOME_DO_QUE_VALE


def copia_da_extensao(mod_id: str, lugares: Lugares) -> Path:
    """A cópia que a extensão com processo lê na própria pasta de dados; a janela nunca a lê."""
    return lugares.dados / mod_id / NOME_DO_ARQUIVO


def deixar_a_copia(mod_id: str, lugares: Lugares, jogo: str | None = None,
                   manifesto: Manifesto | None = None) -> None:
    """O ``opcoes.json`` com a herança e o valor do ``jogo`` (sem ele, o de ``em-cena``) por cima,
    em :func:`caminho_do_que_vale` e na cópia; o que não grava é a recusa do instalador."""
    dados = ler_ou_vazio(caminho(mod_id, lugares), TETO_DO_ARQUIVO)
    jogo = em_cena(mod_id, lugares) if jogo is None else jogo
    proprios = _proprios_aceitos(mod_id, jogo, lugares, manifesto)
    atuais = _objeto_de(caminho(mod_id, lugares))
    herdadas = _com_o_herdado(_o_instalado(mod_id, lugares, manifesto), atuais)
    if proprios or herdadas != atuais:
        dados = (json.dumps({**herdadas, **proprios}, ensure_ascii=False, indent=2)
                 + "\n").encode("utf-8")
    for alvo in (caminho_do_que_vale(mod_id, lugares), copia_da_extensao(mod_id, lugares)):
        if dados or alvo.is_file():
            gravar_na_caixa(alvo, dados or b"{}\n", "A cópia das opções não foi gravada")


def em_cena(mod_id: str, lugares: Lugares) -> str:
    """O jogo em cena que o serviço deixou para ``mod_id``; vazio sem jogo ou sem o arquivo."""
    try:
        texto = ler_da_caixa(caminho_do_em_cena(mod_id, lugares), 64).decode("utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return ""
    return texto if CHAVE_DE_JOGO.match(texto) else ""


def deixar_o_em_cena(mod_id: str, lugares: Lugares, jogo: str | None,
                     manifesto: Manifesto | None = None) -> None:
    """Grava o jogo em cena de ``mod_id`` (``None`` o tira) e refaz a cópia que a extensão lê."""
    alvo = caminho_do_em_cena(mod_id, lugares)
    if jogo:
        gravar_na_caixa(alvo, jogo.encode("utf-8"), "O jogo em cena não foi gravado")
    else:
        with contextlib.suppress(OSError):
            alvo.unlink()
    deixar_a_copia(mod_id, lugares, jogo or "", manifesto)


def _o_instalado(mod_id: str, lugares: Lugares, manifesto: Manifesto | None) -> Manifesto | None:
    with contextlib.suppress(InstalacaoRecusadaError, OSError):
        return manifesto or manifesto_instalado(mod_id, lugares=lugares)
    return None


def _proprios_aceitos(mod_id: str, jogo: str, lugares: Lugares,
                      manifesto: Manifesto | None) -> dict[str, Valor]:
    if not _proprios_de(mod_id, jogo, lugares):
        return {}
    manifesto = _o_instalado(mod_id, lugares, manifesto)
    return {} if manifesto is None else do_jogo(manifesto, jogo, lugares)


def _traduzido(mapa: dict[str, str | bool], valor: Any) -> tuple[bool, Any]:
    for chave, novo in mapa.items():
        with contextlib.suppress(ValueError):
            lido = json.loads(chave)
            if lido == valor and isinstance(lido, bool) == isinstance(valor, bool):
                return True, novo
    return False, None


def _com_o_herdado(manifesto: Manifesto | None, valores: dict[str, Any]) -> dict[str, Any]:
    """A opção sem valor vale a que o ``herda`` cita e o manifesto não declara mais, e esta sai."""
    if manifesto is None:
        return valores
    declaradas = {o.id for o in manifesto.opcoes}
    herdadas: dict[str, Any] = {}
    lidas: set[str] = set()
    for opcao in manifesto.opcoes:
        if opcao.id in valores or not opcao.herda:
            continue
        for antiga, mapa in opcao.herda.items():
            if antiga in declaradas or antiga not in valores:
                continue
            achou, bruto = _traduzido(mapa, valores[antiga])
            if not achou:
                continue
            with contextlib.suppress(InstalacaoRecusadaError):
                herdadas[opcao.id] = validar(opcao, bruto)
                lidas.add(antiga)
                break
    if not herdadas:
        return valores
    return {**{k: v for k, v in valores.items() if k not in lidas}, **herdadas}


def _proprios_de(mod_id: str, jogo: str, lugares: Lugares) -> dict[str, Any]:
    if not CHAVE_DE_JOGO.match(jogo or ""):
        return {}
    proprios = _objeto_de(caminho_por_jogo(mod_id, lugares)).get(jogo)
    return dict(proprios) if isinstance(proprios, dict) else {}


def padrao_de(opcao: Opcao) -> Valor:
    """O que a opção vale sem escolha: o padrão do manifesto, ou o primeiro jeito de cada tipo."""
    if opcao.tipo == "por_botao":
        return _por_botao_inteiro(opcao, opcao.padrao if isinstance(opcao.padrao, dict) else {})
    if opcao.tipo == "livre":
        return _formas_validas(opcao, opcao.padrao or {})
    if opcao.padrao is not None:
        if opcao.tipo == "cor" and isinstance(opcao.padrao, str):
            return opcao.padrao.lower()
        if opcao.tipo == "endereco" and isinstance(opcao.padrao, str):
            return opcao.padrao.strip()
        return list(opcao.padrao) if isinstance(opcao.padrao, list) else opcao.padrao
    if opcao.tipo in ("endereco", "importar"):
        return ""
    if opcao.tipo == "escolha":
        return opcao.escolhas[0]
    if opcao.tipo == "cor":
        return "#ffffff"
    if opcao.tipo == "jogos":
        return []
    return False if opcao.tipo in ("ligado", "css", "memoria") else 0.0


def validar(opcao: Opcao, valor: Any, *, formas_extras: Sequence[str] = ()) -> Valor:
    """O valor no tipo da opção, ou a recusa dita em uma frase.

    ``formas_extras``: os nomes das formas gravadas no ``livre`` da mesma extensão, que o
    ``por_botao`` e a escolha dos efeitos aceitam além do que o manifesto declara
    (:func:`formas_extras_de`).
    """
    if opcao.tipo in ("ligado", "css", "memoria"):
        if isinstance(valor, bool):
            return valor
        if str(valor).strip().lower() in ("true", "1", "ligado", "sim"):
            return True
        if str(valor).strip().lower() in ("false", "0", "desligado", "não"):
            return False
        raise InstalacaoRecusadaError(f"«{opcao.rotulo}» é ligado ou desligado.")
    if opcao.tipo == "escolha":
        if valor not in opcao.escolhas and not (isinstance(valor, str) and valor in formas_extras):
            raise InstalacaoRecusadaError(f"«{valor}» não é uma das escolhas de «{opcao.rotulo}».")
        return str(valor)
    if opcao.tipo == "cor":
        if not isinstance(valor, str) or not COR_HEXA.match(valor):
            raise InstalacaoRecusadaError(f"«{opcao.rotulo}» pede uma cor no formato #rrggbb.")
        return valor.lower()
    if opcao.tipo == "jogos":
        return _jogos_validos(opcao, valor)
    if opcao.tipo == "endereco":
        return _endereco_valido(opcao, valor)
    if opcao.tipo == "importar":
        return _nome_importado(opcao, valor)
    if opcao.tipo == "por_botao":
        return _por_botao_valido(opcao, valor, formas_extras)
    if opcao.tipo == "livre":
        return _formas_validas(opcao, valor)
    numero = _numero_valido(opcao, valor)
    if opcao.tipo == "deslizante":
        return _na_faixa_do_deslizante(opcao, numero)
    return numero


def _numero_valido(opcao: Opcao, valor: Any) -> float:
    try:
        numero = float(str(valor).replace(",", "."))
    except ValueError:
        raise InstalacaoRecusadaError(f"«{opcao.rotulo}» pede um número.") from None
    if numero != numero or numero in (float("inf"), float("-inf")):
        raise InstalacaoRecusadaError(f"«{opcao.rotulo}» pede um número.")
    return numero


def _na_faixa_do_deslizante(opcao: Opcao, numero: float) -> float:
    """O número no degrau mais perto do passo; fora da faixa do manifesto, a recusa."""
    minimo, maximo, passo = opcao.minimo, opcao.maximo, opcao.passo
    if minimo is None or maximo is None or passo is None:
        raise InstalacaoRecusadaError(f"«{opcao.rotulo}» não declara a faixa.")
    if not minimo <= numero <= maximo:
        raise InstalacaoRecusadaError(
            f"«{opcao.rotulo}» vai de {minimo:g} a {maximo:g}; {numero:g} está fora.")
    degraus = round((numero - minimo) / passo)
    return min(maximo, round(minimo + degraus * passo, 6))


def _jogos_validos(opcao: Opcao, valor: Any) -> list[str]:
    """A lista de chaves de jogo, sem repetir e na ordem em que veio."""
    if not isinstance(valor, (list, tuple)) or not all(
        isinstance(x, str) and CHAVE_DE_JOGO.match(x) for x in valor
    ):
        raise InstalacaoRecusadaError(f"«{opcao.rotulo}» pede uma lista de jogos.")
    return list(dict.fromkeys(valor))


def _endereco_valido(opcao: Opcao, valor: Any) -> str:
    """``host:porta`` num campo só; o vazio é o endereço que ainda não se escolheu."""
    texto = valor.strip() if isinstance(valor, str) else None
    if texto == "":
        return ""
    if texto is None or endereco_valido(texto) is None:
        raise InstalacaoRecusadaError(
            f"«{opcao.rotulo}» pede o IP e a porta, como 192.168.0.10:8080.")
    return texto


def _nome_importado(opcao: Opcao, valor: Any) -> str:
    """O nome do arquivo importado, só para a tela; o vazio é «nada importado». O arquivo em si
    entra pelo ``importados.importar``, nunca por aqui."""
    if not isinstance(valor, str) or len(valor) > 60 or not all(c.isprintable() for c in valor):
        raise InstalacaoRecusadaError(f"«{opcao.rotulo}» guarda o nome do arquivo importado.")
    return valor.strip()


def _por_botao_inteiro(opcao: Opcao, escolhidas: dict[str, Any]) -> dict[str, str]:
    """A forma de cada botão da janela: a escolhida, ou a do padrão, ou a primeira declarada."""
    padrao: dict[str, Any] = opcao.padrao if isinstance(opcao.padrao, dict) else {}
    primeira = next(iter(opcao.formas))
    return {b: escolhidas.get(b) or padrao.get(b) or primeira for b in opcao.botoes_da_janela}


def _por_botao_valido(opcao: Opcao, valor: Any, extras: Sequence[str] = ()) -> dict[str, str]:
    """``{botão: forma}``, só com os botões e as formas da opção (e as ``extras``, do ``livre``); o
    que falta vale o padrão."""
    if not isinstance(valor, dict) or any(
        b not in opcao.botoes_da_janela or not isinstance(f, str)
        or (f not in opcao.formas and f not in extras)
        for b, f in valor.items()
    ):
        raise InstalacaoRecusadaError(f"«{opcao.rotulo}» pede uma forma declarada para cada botão.")
    return _por_botao_inteiro(opcao, valor)


def _formas_validas(opcao: Opcao, valor: Any) -> Formas:
    """As formas gravadas do ``livre``: ``{nome: [[força 0..1, segundos], ...]}``, até 16."""
    from hefesto_dualsense4unix.mods.manifesto import FORMAS_POR_OPCAO

    if not isinstance(valor, dict) or len(valor) > FORMAS_POR_OPCAO or not all(
            forma_valida(n, f) for n, f in valor.items()):
        raise InstalacaoRecusadaError(
            f"«{opcao.rotulo}» guarda até {FORMAS_POR_OPCAO} formas de passos [força, segundos].")
    return {n: [[float(a), float(b)] for a, b in f] for n, f in valor.items()}


def formas_do_livre(manifesto: Manifesto, valores: dict[str, Any]) -> Formas:
    """As formas gravadas no ``livre`` da extensão, pelo valor de agora (``{}`` sem ``livre``)."""
    livre = manifesto.opcao_livre
    if livre is None:
        return {}
    try:
        return _formas_validas(livre, valores.get(livre.id, {}))
    except InstalacaoRecusadaError:
        return {}


def por_botao_dos_efeitos(manifesto: Manifesto, opcao: Opcao) -> Opcao | None:
    """O ``por_botao`` cujas formas a opção escolhe: ele mesmo, ou, numa ``escolha``, o primeiro
    ``por_botao`` da extensão em cujas ``formas`` está cada uma das ``escolhas`` (os efeitos);
    senão ``None``. A entrada que oferece só parte das formas dos botões também é dos efeitos."""
    if opcao.tipo == "por_botao":
        return opcao
    if opcao.tipo != "escolha" or not opcao.escolhas:
        return None
    return next((o for o in manifesto.opcoes
                 if o.tipo == "por_botao" and set(opcao.escolhas) <= set(o.formas)), None)


def formas_da_opcao(manifesto: Manifesto, opcao: Opcao, valores: dict[str, Any]) -> Formas:
    """As formas que a opção escolhe, pelo nome: as do :func:`por_botao_dos_efeitos` e as gravadas
    no ``livre`` da mesma extensão; ``{}`` na opção que não escolhe forma."""
    dono = por_botao_dos_efeitos(manifesto, opcao)
    if dono is None:
        return {}
    return {**dono.formas, **formas_do_livre(manifesto, valores)}


def formas_extras_de(manifesto: Manifesto, opcao: Opcao, valores: dict[str, Any]
                     ) -> tuple[str, ...]:
    """Os nomes das formas gravadas no ``livre`` que a opção aceita além das declaradas."""
    if por_botao_dos_efeitos(manifesto, opcao) is None:
        return ()
    return tuple(formas_do_livre(manifesto, valores))


def escolha_de_conexao(manifesto: Manifesto, opcao: Opcao) -> bool:
    """A ``escolha`` que uma linha do mapa das conexões oferece pelo nome (o adaptador)."""
    return opcao.tipo == "escolha" and any(
        liga.escolha == opcao.id for liga in manifesto.conexoes.values())


def nome_de_conexao(valor: Any) -> str | None:
    """O nome que a extensão publica numa conexão (1 a 40 caracteres visíveis), ou ``None``."""
    if not isinstance(valor, str) or not valor.strip() or len(valor) > 40 \
            or not valor.isprintable():
        return None
    return valor


def aceitas_de(manifesto: Manifesto, opcao: Opcao, valores: dict[str, Any],
               valor: Any = None) -> tuple[str, ...]:
    """As formas extras da opção e, na escolha de uma conexão, o nome ``valor``: o nome que a
    extensão publica vale além das ``escolhas`` declaradas."""
    extras = formas_extras_de(manifesto, opcao, valores)
    nome = nome_de_conexao(valor) if escolha_de_conexao(manifesto, opcao) else None
    return (*extras, nome) if nome is not None else extras


def escolhas_de(manifesto: Manifesto, opcao: Opcao, valores: dict[str, Any],
                publicadas: Sequence[str] = ()) -> tuple[str, ...]:
    """O que a lista da escolha oferece: as ``escolhas`` e, na escolha dos efeitos, as formas
    gravadas no ``livre``; na escolha de uma conexão, os nomes que a extensão publica e o valor
    gravado; sem repetir nome."""
    extras = formas_extras_de(manifesto, opcao, valores) if opcao.tipo == "escolha" else ()
    nomes: tuple[str, ...] = ()
    if escolha_de_conexao(manifesto, opcao):
        nomes = tuple(n for n in (*publicadas, valores.get(opcao.id))
                      if isinstance(n, str) and nome_de_conexao(n) is not None)
    return tuple(dict.fromkeys((*opcao.escolhas, *extras, *nomes)))


def chave_do_modo(manifesto: Manifesto) -> str | None:
    """A chave do modo do ``livre`` com ``modos`` (``<id>:modo``), ou ``None``."""
    livre = manifesto.opcao_livre
    return f"{livre.id}:modo" if livre is not None and livre.modos else None


def modo_valido(valor: Any) -> str:
    """O modo do ``livre``: ``soltar``, ``segurar`` ou ``repetir``, ou a recusa dita."""
    if not isinstance(valor, str) or valor not in MODOS_DO_LIVRE:
        raise InstalacaoRecusadaError(f"«{valor}» não é Soltar, Segurar nem Repetir.")
    return valor


def _objeto_de(alvo: Path) -> dict[str, Any]:
    try:
        bruto = json.loads(ler_da_caixa(alvo, TETO_DO_ARQUIVO).decode("utf-8"))
    except OSError:
        return {}
    except (ValueError, RecursionError):
        bruto = None
    if isinstance(bruto, dict):
        return bruto
    dizer_a_recusa(alvo, "nao_e_um_objeto")
    return {}


def _guardados(mod_id: str, lugares: Lugares) -> dict[str, Any]:
    return _objeto_de(caminho(mod_id, lugares))


def ler(manifesto: Manifesto, lugares: Lugares, jogo: str | None = None) -> dict[str, Valor]:
    """O valor de agora de cada opção: o guardado, se o manifesto o aceita; senão o padrão. Com
    ``jogo``, o valor próprio dele vale por cima, na opção que o tem."""
    guardados = _com_o_herdado(manifesto, _guardados(manifesto.id, lugares))
    saida: dict[str, Valor] = {}
    for opcao in sorted(manifesto.opcoes, key=lambda o: o.tipo != "livre"):
        bruto = guardados.get(opcao.id)
        extras = aceitas_de(manifesto, opcao, saida, bruto)
        if opcao.tipo == "por_botao" and isinstance(bruto, dict):
            bruto = {b: f for b, f in bruto.items()
                     if isinstance(f, str) and (f in opcao.formas or f in extras)}
        try:
            saida[opcao.id] = validar(opcao, bruto, formas_extras=extras) if (
                opcao.id in guardados) else padrao_de(opcao)
        except InstalacaoRecusadaError:
            saida[opcao.id] = padrao_de(opcao)
    lidas = {o.id: saida[o.id] for o in manifesto.opcoes}
    chave = chave_do_modo(manifesto)
    if chave is not None:
        bruto = guardados.get(chave)
        lidas[chave] = bruto if bruto in MODOS_DO_LIVRE else MODOS_DO_LIVRE[0]
    if jogo:
        lidas.update(do_jogo(manifesto, jogo, lugares))
    return lidas


def do_jogo(manifesto: Manifesto, jogo: str, lugares: Lugares) -> dict[str, Valor]:
    """O valor próprio de ``jogo`` em cada opção que o tem e que o manifesto ainda aceita; o que
    não vale por jogo, ou já não se valida, fica de fora (a opção cai no padrão)."""
    proprios = _com_o_herdado(manifesto, _proprios_de(manifesto.id, jogo, lugares))
    saida: dict[str, Valor] = {}
    for opcao in manifesto.opcoes:
        if opcao.id not in proprios or not vale_por_jogo(manifesto, opcao):
            continue
        with contextlib.suppress(InstalacaoRecusadaError):
            saida[opcao.id] = validar(
                opcao, proprios[opcao.id],
                formas_extras=aceitas_de(manifesto, opcao, {}, proprios[opcao.id]))
    return saida


def guardar(manifesto: Manifesto, opcao_id: str, valor: Any, lugares: Lugares,
            jogo: str | None = None) -> Valor:
    """Valida e grava UMA opção (ou o modo do ``livre``), preservando as outras (arquivo novo e
    ``rename``, em ``0600``). Com ``jogo``, grava o valor próprio dele, só na opção que vale por
    jogo, e deixa o padrão como está."""
    if jogo:
        return _guardar_por_jogo(manifesto, opcao_id, valor, lugares, jogo)
    opcao = next((o for o in manifesto.opcoes if o.id == opcao_id), None)
    modo = opcao_id == chave_do_modo(manifesto)
    if opcao is None and not modo:
        raise InstalacaoRecusadaError(f"«{manifesto.nome}» não tem a opção «{opcao_id}».")
    if opcao is not None and opcao.tipo == "memoria":
        raise InstalacaoRecusadaError(f"«{opcao.rotulo}» é a chave do jogo em cena, não uma opção.")
    atuais = ler(manifesto, lugares)
    certo = modo_valido(valor) if opcao is None else validar(
        opcao, valor, formas_extras=aceitas_de(manifesto, opcao, atuais, valor))
    atuais[opcao_id] = certo
    memorias = {o.id for o in manifesto.opcoes if o.tipo == "memoria"}
    _gravar(manifesto, {k: v for k, v in atuais.items() if k not in memorias}, lugares)
    return certo


def _opcao_por_jogo(manifesto: Manifesto, opcao_id: str, jogo: str) -> Opcao:
    if not CHAVE_DE_JOGO.match(jogo):
        raise InstalacaoRecusadaError(f"«{jogo}» não é a chave de um jogo.")
    opcao = next((o for o in manifesto.opcoes if o.id == opcao_id), None)
    if opcao is None:
        raise InstalacaoRecusadaError(f"«{manifesto.nome}» não tem a opção «{opcao_id}».")
    if not vale_por_jogo(manifesto, opcao):
        raise InstalacaoRecusadaError(f"«{opcao.rotulo}» vale para todo jogo, não por jogo.")
    return opcao


def _guardar_por_jogo(manifesto: Manifesto, opcao_id: str, valor: Any, lugares: Lugares,
                      jogo: str) -> Valor:
    opcao = _opcao_por_jogo(manifesto, opcao_id, jogo)
    certo = validar(opcao, valor, formas_extras=aceitas_de(manifesto, opcao, {}, valor))
    todos = _objeto_de(caminho_por_jogo(manifesto.id, lugares))
    proprios = todos.get(jogo)
    todos[jogo] = {**_com_o_herdado(manifesto, proprios if isinstance(proprios, dict) else {}),
                   opcao_id: certo}
    _gravar_por_jogo(manifesto, todos, lugares)
    return certo


def ao_padrao(manifesto: Manifesto, opcao_id: str, jogo: str, lugares: Lugares) -> None:
    """Tira o valor próprio de ``jogo`` na opção, que passa a valer o padrão no jogo. Sem valor
    próprio, nada muda."""
    _opcao_por_jogo(manifesto, opcao_id, jogo)
    todos = _objeto_de(caminho_por_jogo(manifesto.id, lugares))
    proprios = todos.get(jogo)
    proprios = _com_o_herdado(manifesto, proprios) if isinstance(proprios, dict) else proprios
    if not isinstance(proprios, dict) or opcao_id not in proprios:
        return
    resto = {k: v for k, v in proprios.items() if k != opcao_id}
    if resto:
        todos[jogo] = resto
    else:
        del todos[jogo]
    _gravar_por_jogo(manifesto, todos, lugares)


def _gravar_por_jogo(manifesto: Manifesto, todos: dict[str, Any], lugares: Lugares) -> None:
    dados = _texto_que_se_le(todos)
    if dados is None:
        raise InstalacaoRecusadaError("A opção não foi gravada: o arquivo não se leria de volta.")
    gravar_na_caixa(caminho_por_jogo(manifesto.id, lugares), dados, "A opção não foi gravada")
    _refazer_a_copia(manifesto, lugares)


def _refazer_a_copia(manifesto: Manifesto, lugares: Lugares) -> None:
    if manifesto.processo is not None:
        try:
            deixar_a_copia(manifesto.id, lugares, manifesto=manifesto)
        except InstalacaoRecusadaError as exc:
            logger.warning("mods_opcoes_sem_copia", mod=manifesto.id, err=str(exc))


def _profundidade(valor: Any) -> int:
    """Quantos níveis de lista e objeto ``valor`` aninha, contados sem recursão."""
    maior = 0
    pilha: list[tuple[Any, int]] = [(valor, 1)]
    while pilha:
        atual, nivel = pilha.pop()
        if isinstance(atual, dict):
            filhos: Iterable[Any] = atual.values()
        elif isinstance(atual, list):
            filhos = atual
        else:
            continue
        maior = max(maior, nivel)
        pilha.extend((filho, nivel + 1) for filho in filhos)
    return maior


def _texto_que_se_le(valores: dict[str, Any]) -> bytes | None:
    """O JSON que o ``ler`` relê, ou ``None``: fundo além de ``PROFUNDIDADE_MAXIMA`` ou além do
    teto. A profundidade se mede antes do ``dump``, que não chega a descer pelo fundo."""
    if _profundidade(valores) > PROFUNDIDADE_MAXIMA:
        return None
    dados = (json.dumps(valores, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    return dados if len(dados) <= TETO_DO_ARQUIVO else None


def _gravar(manifesto: Manifesto, valores: dict[str, Any], lugares: Lugares) -> None:
    """Grava o arquivo da pessoa e, na extensão com processo, a cópia da pasta de dados."""
    dados = _texto_que_se_le(valores)
    if dados is None:
        raise InstalacaoRecusadaError("A opção não foi gravada: o arquivo não se leria de volta.")
    gravar_na_caixa(caminho(manifesto.id, lugares), dados, "A opção não foi gravada")
    _refazer_a_copia(manifesto, lugares)


def herdar(manifesto: Manifesto, antigas: Sequence[str], lugares: Lugares, *,
           ligadas: Sequence[str] = ()) -> dict[str, Valor]:
    """As escolhas das extensões ``antigas`` que ``manifesto`` aceita, gravadas nas dele.

    Passa a escolha de id igual cujo valor a opção da nova valida. A que já foi feita na nova
    vale mais (fica); o que a nova não tem ou não aceita fica no padrão de produto, e nada se grava.
    Entre duas antigas, a primeira da lista vale. O ``herda`` de uma opção traduz a escolha de
    outra opção da antiga, só das ``ligadas`` (as que estavam ligadas antes da troca). Devolve o
    que foi herdado.
    """
    feitas = _guardados(manifesto.id, lugares)
    herdadas: dict[str, Valor] = {}
    for opcao in sorted(manifesto.opcoes, key=lambda o: o.tipo != "livre"):
        extras = formas_extras_de(manifesto, opcao, {**feitas, **herdadas})
        if _escolhida(opcao, feitas, extras):
            continue
        for mod_id in antigas:
            for bruto in _o_que_a_antiga_passa(opcao, mod_id, lugares, mod_id in ligadas):
                with contextlib.suppress(InstalacaoRecusadaError):
                    herdadas[opcao.id] = validar(opcao, bruto, formas_extras=extras)
                    break
            if opcao.id in herdadas:
                break
    chave = chave_do_modo(manifesto)
    if chave is not None and feitas.get(chave) not in MODOS_DO_LIVRE[1:]:
        for mod_id in antigas:
            if (antigo := _guardados(mod_id, lugares).get(chave)) in MODOS_DO_LIVRE[1:]:
                herdadas[chave] = antigo
                break
    if herdadas:
        completo = {**feitas, **herdadas}
        _gravar(manifesto, completo if _texto_que_se_le(completo) else herdadas, lugares)
    return herdadas


def _o_que_a_antiga_passa(opcao: Opcao, mod_id: str, lugares: Lugares,
                          ligada: bool) -> list[Any]:
    """Os valores que a antiga oferece à opção: o guardado de id igual e, pelo ``herda``, o
    valor de outra opção traduzido pelo mapa (a chave é o valor da antiga em JSON). O ``herda`` lê o
    valor que valia na antiga ligada, padrão incluído; da desligada não lê nada, porque o que
    a desligada guardava não era o que quem usa via."""
    bruto = _guardados(mod_id, lugares)
    valores = [bruto[opcao.id]] if opcao.id in bruto else []
    if not opcao.herda or not ligada:
        return valores
    from hefesto_dualsense4unix.mods.manifesto import ManifestoRecusadoError, ler_manifesto

    try:
        antigo = ler(ler_manifesto(lugares.codigo / mod_id, exigir_api=False), lugares)
    except ManifestoRecusadoError:
        antigo = dict(bruto)
    for outra, mapa in opcao.herda.items():
        achou, novo = _traduzido(mapa, antigo.get(outra)) if outra in antigo else (False, None)
        if achou:
            valores.append(novo)
    return valores


def aparecem(manifesto: Manifesto, valores: dict[str, Any],
             presentes: Collection[str] | None = ()) -> frozenset[str]:
    """As opções que a janela mostra com ``valores`` (o guardado, com o rascunho por cima): a que
    declara ``aparece_com`` aparece quando cada outra vale o pedido E também aparece, e o
    ``@presente`` quando um dos nomes pedidos está nos ``presentes`` que a extensão publica, ou
    quando a extensão ainda não publicou nenhum (``None``). Só da tela: a escondida segue guardada
    e indo à extensão."""
    por_id = {o.id: o for o in manifesto.opcoes}
    vistas: dict[str, bool] = {}

    def aparece(opcao: Opcao) -> bool:
        if opcao.id not in vistas:
            vistas[opcao.id] = False
            vistas[opcao.id] = all(
                _presente(pedido, presentes) if alvo == PRESENTE_NO_ESTADO
                else alvo in por_id and aparece(por_id[alvo]) and _vale(valores.get(alvo), pedido)
                for alvo, pedido in (opcao.aparece_com or {}).items())
        return vistas[opcao.id]

    return frozenset(o.id for o in manifesto.opcoes if aparece(o))


def _presente(pedido: str | bool | list[str], presentes: Collection[str] | None) -> bool:
    if presentes is None:
        return True
    return any(n in presentes for n in (pedido if isinstance(pedido, list) else [pedido]))


def _vale(valor: Any, pedido: str | bool | list[str]) -> bool:
    if isinstance(pedido, bool):
        return isinstance(valor, bool) and valor is pedido
    return valor in pedido if isinstance(pedido, list) else valor == pedido


def _escolhida(opcao: Opcao, guardados: dict[str, Any], extras: Sequence[str] = ()) -> bool:
    """O ``guardar`` grava o arquivo inteiro, com o padrão de cada opção que ninguém tocou: só o
    valor válido e diferente do padrão é escolha de quem usa."""
    if opcao.id not in guardados:
        return False
    try:
        return validar(opcao, guardados[opcao.id], formas_extras=extras) != padrao_de(opcao)
    except InstalacaoRecusadaError:
        return False


__all__ = ["NOME_DO_ARQUIVO", "NOME_POR_JOGO", "Formas", "Valor", "ao_padrao", "aparecem",
           "chave_do_modo", "deixar_o_em_cena", "do_jogo", "em_cena", "escolhas_de",
           "formas_da_opcao", "formas_do_livre", "formas_extras_de", "guardar", "herdar", "ler",
           "modo_valido", "padrao_de", "por_botao_dos_efeitos", "vale_por_jogo", "validar"]
