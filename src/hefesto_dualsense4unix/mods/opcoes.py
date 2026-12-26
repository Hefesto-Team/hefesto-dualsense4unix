from __future__ import annotations

import contextlib
import json
from collections.abc import Collection, Iterable, Sequence
from pathlib import Path
from typing import Any

from hefesto_dualsense4unix.core.acoes_de_botao import TOKEN_NADA
from hefesto_dualsense4unix.mods.instalador import (
    InstalacaoRecusadaError,
    Lugares,
    a_vez_da_extensao,
    gravar_na_caixa,
    manifesto_instalado,
    pasta_da_pessoa,
)
from hefesto_dualsense4unix.mods.leitura_da_caixa import dizer_a_recusa, ler_da_caixa, ler_ou_vazio
from hefesto_dualsense4unix.mods.manifesto import (
    APERTO_LONGO,
    CHAVE_DE_JOGO,
    COR_DO_JOGADOR,
    COR_HEXA,
    MODOS_DO_LIVRE,
    PRESENTE_NO_ESTADO,
    TIPOS_QUE_A_EXTENSAO_DIZ,
    Manifesto,
    Opcao,
    acao_do_botao_acao,
    botao_do_atalho,
    endereco_valido,
    forma_valida,
)
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

NOME_DO_ARQUIVO = "opcoes.json"
NOME_POR_JOGO = "por-jogo.json"
NOME_EM_CENA = "em-cena"
TETO_DO_EM_CENA = 1024
NOME_DO_QUE_VALE = "opcoes-de-agora.json"
TIPOS_POR_JOGO = frozenset({"ligado", "escolha", "cor", "deslizante", "numero", "endereco",
                            "botao_acao"})
CHAVES_DO_JOGO = frozenset({"memoria", "nativo"})
TETO_DO_ARQUIVO = 1024 * 1024
PROFUNDIDADE_MAXIMA = 32
PRAZO_DA_VEZ_S = 2.0

Formas = dict[str, list[list[float]]]
Botoes = dict[str, str]
Valor = (str | bool | float | list[str] | dict[str, str] | dict[str, Botoes]
         | dict[str, str | list[str]] | Formas)


def caminho(mod_id: str, lugares: Lugares) -> Path:
    return pasta_da_pessoa(mod_id, lugares) / NOME_DO_ARQUIVO


def caminho_por_jogo(mod_id: str, lugares: Lugares) -> Path:
    return pasta_da_pessoa(mod_id, lugares) / NOME_POR_JOGO


def caminho_do_em_cena(mod_id: str, lugares: Lugares) -> Path:
    return pasta_da_pessoa(mod_id, lugares) / NOME_EM_CENA


def vale_por_jogo(manifesto: Manifesto, opcao: Opcao) -> bool:
    return (opcao.tipo in TIPOS_POR_JOGO and opcao.id != manifesto.chave
            and not manifesto.prepara_de_novo_com(opcao.id))


def caminho_do_que_vale(mod_id: str, lugares: Lugares) -> Path:
    return pasta_da_pessoa(mod_id, lugares) / NOME_DO_QUE_VALE


def copia_da_extensao(mod_id: str, lugares: Lugares) -> Path:
    return lugares.dados / mod_id / NOME_DO_ARQUIVO


Marca = tuple[int, int] | None


def marca_do_que_vale(mod_id: str, lugares: Lugares) -> Marca:
    try:
        visto = caminho_do_que_vale(mod_id, lugares).stat()
    except OSError:
        return None
    return visto.st_mtime_ns, visto.st_ino


def a_vez_de_gravar(mod_id: str, nome: str,
                    lugares: Lugares) -> contextlib.AbstractContextManager[None]:
    return a_vez_da_extensao(mod_id, lugares, "opcoes", prazo=PRAZO_DA_VEZ_S,
                             recusa=f"A opção de «{nome}» não foi gravada")


def deixar_a_copia(mod_id: str, lugares: Lugares, jogo: str | None = None,
                   manifesto: Manifesto | None = None) -> None:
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
    try:
        bruto = ler_da_caixa(caminho_do_em_cena(mod_id, lugares), TETO_DO_EM_CENA)
        texto = bruto.decode("utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return ""
    return texto if CHAVE_DE_JOGO.match(texto) else ""


def deixar_o_em_cena(mod_id: str, lugares: Lugares, jogo: str | None,
                     manifesto: Manifesto | None = None) -> None:
    alvo = caminho_do_em_cena(mod_id, lugares)
    if jogo:
        gravar_na_caixa(alvo, jogo.encode("utf-8"), "O jogo em cena não foi gravado")
    else:
        with contextlib.suppress(OSError):
            alvo.unlink()
    with a_vez_de_gravar(mod_id, manifesto.nome if manifesto else mod_id, lugares):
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
    if opcao.tipo == "por_botao":
        return _por_botao_inteiro(opcao, opcao.padrao if isinstance(opcao.padrao, dict) else {})
    if opcao.tipo == "livre":
        return _formas_validas(opcao, opcao.padrao or {})
    if opcao.tipo == "botao_acao":
        return de_fabrica(opcao)
    if opcao.tipo == "atalho":
        return _atalho_valido(opcao, opcao.padrao or ATALHO_DE_FABRICA)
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
    return False if opcao.tipo in ("ligado", "css", "memoria", "nativo") else 0.0


def validar(opcao: Opcao, valor: Any, *, formas_extras: Sequence[str] = ()) -> Valor:
    if opcao.tipo in ("ligado", "css", "memoria", "nativo"):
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
        if valor == COR_DO_JOGADOR and opcao.padrao == COR_DO_JOGADOR:
            return COR_DO_JOGADOR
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
    if opcao.tipo == "botao_acao":
        return _botao_acao_valido(opcao, valor)
    if opcao.tipo == "atalho":
        return _atalho_valido(opcao, valor)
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
    minimo, maximo, passo = opcao.minimo, opcao.maximo, opcao.passo
    if minimo is None or maximo is None or passo is None:
        raise InstalacaoRecusadaError(f"«{opcao.rotulo}» não declara a faixa.")
    if not minimo <= numero <= maximo:
        raise InstalacaoRecusadaError(
            f"«{opcao.rotulo}» vai de {minimo:g} a {maximo:g}; {numero:g} está fora.")
    degraus = round((numero - minimo) / passo)
    return min(maximo, round(minimo + degraus * passo, 6))


def _jogos_validos(opcao: Opcao, valor: Any) -> list[str]:
    if not isinstance(valor, (list, tuple)) or not all(
        isinstance(x, str) and CHAVE_DE_JOGO.match(x) for x in valor
    ):
        raise InstalacaoRecusadaError(f"«{opcao.rotulo}» pede uma lista de jogos.")
    return list(dict.fromkeys(valor))


def _endereco_valido(opcao: Opcao, valor: Any) -> str:
    texto = valor.strip() if isinstance(valor, str) else None
    if texto == "":
        return ""
    if texto is None or endereco_valido(texto) is None:
        raise InstalacaoRecusadaError(
            f"«{opcao.rotulo}» pede o IP e a porta, como 192.168.0.10:8080.")
    return texto


def _nome_importado(opcao: Opcao, valor: Any) -> str:
    if not isinstance(valor, str) or len(valor) > 60 or not all(c.isprintable() for c in valor):
        raise InstalacaoRecusadaError(f"«{opcao.rotulo}» guarda o nome do arquivo importado.")
    return valor.strip()


def _por_botao_inteiro(opcao: Opcao, escolhidas: dict[str, Any]) -> dict[str, str]:
    padrao: dict[str, Any] = opcao.padrao if isinstance(opcao.padrao, dict) else {}
    primeira = next(iter(opcao.formas))
    return {b: escolhidas.get(b) or padrao.get(b) or primeira for b in opcao.botoes_da_janela}


def _por_botao_valido(opcao: Opcao, valor: Any, extras: Sequence[str] = ()) -> dict[str, str]:
    if not isinstance(valor, dict) or any(
        b not in opcao.botoes_da_janela or not isinstance(f, str)
        or (f not in opcao.formas and f not in extras)
        for b, f in valor.items()
    ):
        raise InstalacaoRecusadaError(f"«{opcao.rotulo}» pede uma forma declarada para cada botão.")
    return _por_botao_inteiro(opcao, valor)


def _botoes_de_fabrica(opcao: Opcao, mapa: Any) -> Botoes:
    pedido = mapa if isinstance(mapa, dict) else {}
    return {b: str(pedido.get(b, TOKEN_NADA)) for b in opcao.botoes}


def de_fabrica(opcao: Opcao) -> Botoes | dict[str, Botoes]:
    padrao = opcao.padrao if isinstance(opcao.padrao, dict) else {}
    if not opcao.conjuntos:
        return _botoes_de_fabrica(opcao, padrao)
    return {c: _botoes_de_fabrica(opcao, padrao.get(c)) for c in opcao.escolhas_dos_conjuntos}


def _um_mapa_valido(opcao: Opcao, mapa: Any, base: Botoes) -> Botoes:
    if not isinstance(mapa, dict) or any(
            b not in opcao.botoes or not _acao_da_opcao(opcao, t) for b, t in mapa.items()):
        raise InstalacaoRecusadaError(f"«{opcao.rotulo}» pede uma ação da lista para cada botão.")
    return {**base, **{b: str(t) for b, t in mapa.items()}}


def _acao_da_opcao(opcao: Opcao, token: Any) -> bool:
    from hefesto_dualsense4unix.core import acessivel

    if not acao_do_botao_acao(opcao, token):
        return False
    gravada = token not in {t for _g, lista in acessivel.acoes_da_grade(opcao.acoes_da_extensao)
                            for t in lista}
    return opcao.outra_tecla or not gravada


def _botao_acao_valido(opcao: Opcao, valor: Any) -> Botoes | dict[str, Botoes]:
    fabrica = de_fabrica(opcao)
    if not opcao.conjuntos:
        return _um_mapa_valido(opcao, valor, fabrica)  # type: ignore[arg-type]
    if not isinstance(valor, dict) or any(c not in fabrica for c in valor):
        raise InstalacaoRecusadaError(f"«{opcao.rotulo}» guarda os botões de cada conjunto.")
    return {c: _um_mapa_valido(opcao, valor.get(c, {}), base)  # type: ignore[arg-type]
            for c, base in fabrica.items()}


ATALHO_DE_FABRICA = {"botoes": ["ps"], "gesto": APERTO_LONGO}


def _atalho_valido(opcao: Opcao, valor: Any) -> dict[str, str | list[str]]:
    botoes = valor.get("botoes") if isinstance(valor, dict) else None
    gesto = valor.get("gesto") if isinstance(valor, dict) else None
    if not isinstance(botoes, list) or len(botoes) != 1 or not botao_do_atalho(botoes[0]):
        raise InstalacaoRecusadaError(f"«{opcao.rotulo}» grava um botão do controle.")
    if botoes[0] in opcao.botoes_so_do_longo:
        gesto = APERTO_LONGO
    if gesto not in (opcao.gestos or [APERTO_LONGO]):
        raise InstalacaoRecusadaError(f"«{gesto}» não é um dos apertos de «{opcao.rotulo}».")
    return {"botoes": [str(botoes[0])], "gesto": str(gesto)}


def conjunto_mudado(opcao: Opcao, valor: Any, conjunto: str) -> bool:
    if not opcao.conjuntos or not isinstance(valor, dict):
        return False
    return valor.get(conjunto) != de_fabrica(opcao).get(conjunto)


def com_o_conjunto_de_fabrica(opcao: Opcao, valor: Any, conjunto: str) -> dict[str, Botoes]:
    fabrica = de_fabrica(opcao)
    atual = _botao_acao_valido(opcao, valor)
    return {**atual, conjunto: fabrica[conjunto]}  # type: ignore[dict-item]


def _formas_validas(opcao: Opcao, valor: Any) -> Formas:
    from hefesto_dualsense4unix.mods.manifesto import FORMAS_POR_OPCAO

    if not isinstance(valor, dict) or len(valor) > FORMAS_POR_OPCAO or not all(
            forma_valida(n, f) for n, f in valor.items()):
        raise InstalacaoRecusadaError(
            f"«{opcao.rotulo}» guarda até {FORMAS_POR_OPCAO} formas de passos [força, segundos].")
    return {n: [[float(a), float(b)] for a, b in f] for n, f in valor.items()}


def formas_do_livre(manifesto: Manifesto, valores: dict[str, Any]) -> Formas:
    livre = manifesto.opcao_livre
    if livre is None:
        return {}
    try:
        return _formas_validas(livre, valores.get(livre.id, {}))
    except InstalacaoRecusadaError:
        return {}


def por_botao_dos_efeitos(manifesto: Manifesto, opcao: Opcao) -> Opcao | None:
    if opcao.tipo == "por_botao":
        return opcao
    if opcao.tipo != "escolha" or not opcao.escolhas:
        return None
    return next((o for o in manifesto.opcoes
                 if o.tipo == "por_botao" and set(opcao.escolhas) <= set(o.formas)), None)


def formas_da_opcao(manifesto: Manifesto, opcao: Opcao, valores: dict[str, Any]) -> Formas:
    dono = por_botao_dos_efeitos(manifesto, opcao)
    if dono is None:
        return {}
    return {**dono.formas, **formas_do_livre(manifesto, valores)}


def formas_extras_de(manifesto: Manifesto, opcao: Opcao, valores: dict[str, Any]
                     ) -> tuple[str, ...]:
    if por_botao_dos_efeitos(manifesto, opcao) is None:
        return ()
    return tuple(formas_do_livre(manifesto, valores))


def escolha_de_conexao(manifesto: Manifesto, opcao: Opcao) -> bool:
    return opcao.tipo == "escolha" and any(
        liga.escolha == opcao.id for liga in manifesto.conexoes.values())


def nome_de_conexao(valor: Any) -> str | None:
    if not isinstance(valor, str) or not valor.strip() or len(valor) > 40 \
            or not valor.isprintable():
        return None
    return valor


def aceitas_de(manifesto: Manifesto, opcao: Opcao, valores: dict[str, Any],
               valor: Any = None) -> tuple[str, ...]:
    extras = formas_extras_de(manifesto, opcao, valores)
    nome = nome_de_conexao(valor) if escolha_de_conexao(manifesto, opcao) else None
    return (*extras, nome) if nome is not None else extras


def escolhas_de(manifesto: Manifesto, opcao: Opcao, valores: dict[str, Any],
                publicadas: Sequence[str] = ()) -> tuple[str, ...]:
    extras = formas_extras_de(manifesto, opcao, valores) if opcao.tipo == "escolha" else ()
    nomes: tuple[str, ...] = ()
    if escolha_de_conexao(manifesto, opcao):
        nomes = tuple(n for n in (*publicadas, valores.get(opcao.id))
                      if isinstance(n, str) and nome_de_conexao(n) is not None)
    return tuple(dict.fromkeys((*opcao.escolhas, *extras, *nomes)))


def chave_do_modo(manifesto: Manifesto) -> str | None:
    livre = manifesto.opcao_livre
    return f"{livre.id}:modo" if livre is not None and livre.modos else None


def modo_valido(valor: Any) -> str:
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
    return _validos_do_jogo(manifesto, _proprios_de(manifesto.id, jogo, lugares))


def _validos_do_jogo(manifesto: Manifesto, brutos: dict[str, Any]) -> dict[str, Valor]:
    proprios = _com_o_herdado(manifesto, brutos)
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
    with a_vez_de_gravar(manifesto.id, manifesto.nome, lugares):
        return _guardar(manifesto, opcao_id, valor, lugares, jogo)


def _guardar(manifesto: Manifesto, opcao_id: str, valor: Any, lugares: Lugares,
             jogo: str | None) -> Valor:
    if jogo:
        return _guardar_por_jogo(manifesto, opcao_id, valor, lugares, jogo)
    opcao = next((o for o in manifesto.opcoes if o.id == opcao_id), None)
    modo = opcao_id == chave_do_modo(manifesto)
    if opcao is None and not modo:
        raise InstalacaoRecusadaError(f"«{manifesto.nome}» não tem a opção «{opcao_id}».")
    if opcao is not None and opcao.tipo == "memoria":
        raise InstalacaoRecusadaError(
            f"«{opcao.rotulo}» é a chave da memória do jogo, não uma opção.")
    if opcao is not None and opcao.tipo == "nativo":
        raise InstalacaoRecusadaError(f"«{opcao.rotulo}» é a chave do jogo nativo, não uma opção.")
    atuais = ler(manifesto, lugares)
    certo = modo_valido(valor) if opcao is None else validar(
        opcao, valor, formas_extras=aceitas_de(manifesto, opcao, atuais, valor))
    atuais[opcao_id] = certo
    empurrados = _empurrados(manifesto, atuais, opcao_id)
    atuais.update(empurrados)
    todos = _objeto_de(caminho_por_jogo(manifesto.id, lugares)) if (
        manifesto.pares_dos_deslizantes) else {}
    if _gravar_o_padrao(manifesto, atuais, [opcao_id, *empurrados], todos, lugares):
        _gravar_por_jogo(manifesto, todos, lugares)
    return certo


def _gravar_o_padrao(manifesto: Manifesto, atuais: dict[str, Any], mexidos: list[str],
                     todos: dict[str, Any], lugares: Lugares) -> bool:
    nos_jogos = _o_par_nos_jogos(manifesto, todos, atuais, mexidos, list(todos))
    memorias = {o.id for o in manifesto.opcoes if o.tipo in CHAVES_DO_JOGO}
    _gravar(manifesto, {k: v for k, v in atuais.items() if k not in memorias}, lugares)
    return nos_jogos


def _os_ditos_validos(manifesto: Manifesto, ditos: dict[str, Any],
                      agora: dict[str, Any]) -> dict[str, Valor]:
    saida: dict[str, Valor] = {}
    for opcao in manifesto.opcoes:
        if (opcao.id not in ditos or opcao.id == manifesto.chave
                or opcao.tipo not in TIPOS_QUE_A_EXTENSAO_DIZ):
            continue
        with contextlib.suppress(InstalacaoRecusadaError):
            certo = validar(opcao, ditos[opcao.id], formas_extras=aceitas_de(
                manifesto, opcao, agora, ditos[opcao.id]))
            if certo != agora[opcao.id]:
                saida[opcao.id] = certo
    return saida


def _sem_os_que_se_cruzam(manifesto: Manifesto, novos: dict[str, Valor], globais: dict[str, Any],
                          proprios: dict[str, Any]) -> dict[str, Valor]:
    novos = dict(novos)
    for _vez in range(len(manifesto.pares_dos_deslizantes) + 1):
        no_padrao = {**globais, **{k: v for k, v in novos.items() if k not in proprios}}
        cruzados = {um for par in manifesto.pares_dos_deslizantes for um in par
                    if any(_numero_de(vista[par[0]]) > _numero_de(vista[par[1]])
                           for vista in (no_padrao, {**globais, **proprios, **novos}))}
        if not cruzados.intersection(novos):
            break
        novos = {k: v for k, v in novos.items() if k not in cruzados}
    return novos


def adotar(manifesto: Manifesto, ditos: dict[str, Any], lugares: Lugares,
           marca: Marca) -> tuple[bool, dict[str, Valor], Marca]:
    with a_vez_de_gravar(manifesto.id, manifesto.nome, lugares):
        if marca_do_que_vale(manifesto.id, lugares) != marca:
            return False, {}, None
        jogo = em_cena(manifesto.id, lugares)
        globais, proprios = ler(manifesto, lugares), do_jogo(manifesto, jogo, lugares)
        novos = _sem_os_que_se_cruzam(
            manifesto, _os_ditos_validos(manifesto, ditos, {**globais, **proprios}),
            globais, proprios)
        no_jogo = {k: v for k, v in novos.items() if k in proprios}
        no_padrao = {k: v for k, v in novos.items() if k not in proprios}
        todos = _objeto_de(caminho_por_jogo(manifesto.id, lugares))
        if no_jogo:
            todos[jogo] = {**_com_o_herdado(manifesto, todos[jogo]), **no_jogo}
        mudou_o_jogo = bool(no_jogo)
        if no_padrao:
            mudou_o_jogo |= _gravar_o_padrao(
                manifesto, {**globais, **no_padrao}, list(no_padrao), todos, lugares)
        if mudou_o_jogo:
            _gravar_por_jogo(manifesto, todos, lugares)
        return True, novos, marca_do_que_vale(manifesto.id, lugares)


def _o_par_nos_jogos(manifesto: Manifesto, todos: dict[str, Any], globais: dict[str, Any],
                     mexidos: list[str], jogos: list[str]) -> bool:
    no_par = {i for par in manifesto.pares_dos_deslizantes for i in par}
    mudou = False
    for jogo in jogos if no_par.intersection(mexidos) else ():
        proprios = todos.get(jogo)
        if not isinstance(proprios, dict) or not CHAVE_DE_JOGO.match(jogo):
            continue
        valores = {**globais, **_validos_do_jogo(manifesto, proprios)}
        empurrados: dict[str, Valor] = {}
        for mexido in mexidos:
            empurrados.update(_empurrados(manifesto, {**valores, **empurrados}, mexido))
        if empurrados:
            todos[jogo] = {**_com_o_herdado(manifesto, proprios), **empurrados}
            mudou = True
    return mudou


def _empurrados(manifesto: Manifesto, valores: dict[str, Any], mexido: str) -> dict[str, Valor]:
    por_id = {o.id: o for o in manifesto.opcoes}
    pares = manifesto.pares_dos_deslizantes
    valores = dict(valores)
    saida: dict[str, Valor] = {}
    fila = [mexido]
    for _vez in range(4 * len(pares) + 1):
        if not fila:
            break
        um = fila.pop()
        for baixo, alto in pares:
            outro = alto if um == baixo else baixo if um == alto else None
            if outro is None or _numero_de(valores[baixo]) <= _numero_de(valores[alto]):
                continue
            valores[outro] = saida[outro] = validar(por_id[outro], valores[um])
            fila.append(outro)
    return saida


def _numero_de(valor: Any) -> float:
    return float(valor) if isinstance(valor, (int, float)) else 0.0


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
    no_jogo = {**ler(manifesto, lugares, jogo), opcao_id: certo}
    todos = _objeto_de(caminho_por_jogo(manifesto.id, lugares))
    proprios = todos.get(jogo)
    todos[jogo] = {**_com_o_herdado(manifesto, proprios if isinstance(proprios, dict) else {}),
                   opcao_id: certo, **_empurrados(manifesto, no_jogo, opcao_id)}
    _gravar_por_jogo(manifesto, todos, lugares)
    return certo


def ao_padrao(manifesto: Manifesto, opcao_id: str, jogo: str, lugares: Lugares) -> None:
    with a_vez_de_gravar(manifesto.id, manifesto.nome, lugares):
        _ao_padrao(manifesto, opcao_id, jogo, lugares)


def _ao_padrao(manifesto: Manifesto, opcao_id: str, jogo: str, lugares: Lugares) -> None:
    _opcao_por_jogo(manifesto, opcao_id, jogo)
    todos = _objeto_de(caminho_por_jogo(manifesto.id, lugares))
    proprios = todos.get(jogo)
    proprios = _com_o_herdado(manifesto, proprios) if isinstance(proprios, dict) else proprios
    if not isinstance(proprios, dict) or opcao_id not in proprios:
        return
    resto = {k: v for k, v in proprios.items() if k != opcao_id}
    if resto:
        todos[jogo] = resto
        _o_par_nos_jogos(manifesto, todos, ler(manifesto, lugares), [opcao_id], [jogo])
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
    if _profundidade(valores) > PROFUNDIDADE_MAXIMA:
        return None
    dados = (json.dumps(valores, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    return dados if len(dados) <= TETO_DO_ARQUIVO else None


def _gravar(manifesto: Manifesto, valores: dict[str, Any], lugares: Lugares) -> None:
    dados = _texto_que_se_le(valores)
    if dados is None:
        raise InstalacaoRecusadaError("A opção não foi gravada: o arquivo não se leria de volta.")
    gravar_na_caixa(caminho(manifesto.id, lugares), dados, "A opção não foi gravada")
    _refazer_a_copia(manifesto, lugares)


def herdar(manifesto: Manifesto, antigas: Sequence[str], lugares: Lugares, *,
           ligadas: Sequence[str] = ()) -> dict[str, Valor]:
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
        completo = {**feitas, **herdadas, **_o_par_herdado(manifesto, lugares, feitas, herdadas)}
        _gravar(manifesto, completo if _texto_que_se_le(completo) else herdadas, lugares)
    return herdadas


def _o_par_herdado(manifesto: Manifesto, lugares: Lugares, feitas: dict[str, Any],
                   herdadas: dict[str, Valor]) -> dict[str, Valor]:
    valores: dict[str, Any] = {**ler(manifesto, lugares), **herdadas}
    saida: dict[str, Valor] = {}
    for baixo, alto in manifesto.pares_dos_deslizantes:
        herdado = next((i for i in (baixo, alto) if i in herdadas), None)
        if herdado is None:
            continue
        outro = alto if herdado == baixo else baixo
        feita = outro not in herdadas and _escolhida(
            next(o for o in manifesto.opcoes if o.id == outro), feitas)
        saida.update(achados := _empurrados(manifesto, valores, outro if feita else herdado))
        valores.update(achados)
    herdadas.update({k: v for k, v in saida.items() if k in herdadas})
    return saida


def _o_que_a_antiga_passa(opcao: Opcao, mod_id: str, lugares: Lugares,
                          ligada: bool) -> list[Any]:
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
    if opcao.id not in guardados:
        return False
    try:
        return validar(opcao, guardados[opcao.id], formas_extras=extras) != padrao_de(opcao)
    except InstalacaoRecusadaError:
        return False


__all__ = ["NOME_DO_ARQUIVO", "NOME_POR_JOGO", "Botoes", "Formas", "Valor", "ao_padrao",
           "aparecem", "chave_do_modo", "com_o_conjunto_de_fabrica", "conjunto_mudado",
           "de_fabrica", "deixar_o_em_cena", "do_jogo", "em_cena", "escolhas_de",
           "formas_da_opcao", "formas_do_livre", "formas_extras_de", "guardar", "herdar", "ler",
           "modo_valido", "padrao_de", "por_botao_dos_efeitos", "vale_por_jogo", "validar"]
