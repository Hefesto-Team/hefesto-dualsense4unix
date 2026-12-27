#!/usr/bin/env python3
from __future__ import annotations

import contextlib
import dataclasses as _dataclasses
import html
import json
import math
import os
import re
import sys
import threading
import time
from contextvars import ContextVar
from typing import Any

from hefesto_dualsense4unix.app.actions import external_controllers as _marcas
from hefesto_dualsense4unix.core import nomes_dos_botoes as _nomes_dos_botoes
from hefesto_dualsense4unix.core.numeros_da_sony import (
    PID_DUALSENSE_EDGE_TEXTO,
    PID_DUALSENSE_TEXTO,
    PIDS_DUALSHOCK_4_TEXTO,
    VID_SONY_TEXTO,
)
from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
from hefesto_dualsense4unix.interface import dados_do_mapa as _dados_do_mapa
from hefesto_dualsense4unix.interface.monta import dono_na_linha
from hefesto_dualsense4unix.utils.espera import prontos_para_ler
from hefesto_dualsense4unix.utils.maquina import RESPOSTA_NAO_SEI, TIPOS_DE_RADIO
from hefesto_dualsense4unix.utils.nome_do_controle import (
    ALIAS_QUE_E_ENDERECO,
    e_nome_do_usuario,
    nome_dado,
    nome_sem_dono,
)
from hefesto_dualsense4unix.utils.nome_do_controle import SEM_NOME as CONTROLE_SEM_NOME

from . import (
    TODOS_OS_LUGARES,
    TRAVESSAO,
    Contexto,
    ao_abrir,
    em_fundo,
    fios,
    jogador_e_nome,
    modelo_de,
    nome_do_jogador,
    perfil,
    registrar,
)

SEM_DONO: dict[str, str] = {}


_DECLARACAO: object | None = None

_MESA_DO_RADIO: object | None = None


_EXTRAS: tuple[object, ...] = ()

_ORDENS_NA_TELA: tuple[Any | None, ...] = ()


_DISPENSADAS: dict[str, str] = {}

VOLTA_QUANDO = "se você mudar os cabos"

ORDEM_IGNORADA_VOLTA = f"volta sozinha {VOLTA_QUANDO}"

DICA_DO_IGNORAR = ("Ignora este conselho. Ele fica em cinza na lista e volta "
                   f"sozinho {VOLTA_QUANDO}.")

DICA_DO_DESFAZER = "Traz esta recomendação de volta para a lista."

_EXAME_PEDIDO: bool = False
_EXAME_NO_AR = threading.Lock()

_ULTIMO_ESTADO: dict[str, Any] = {}

_DONGLES: Any = None


def _declaracao(recarregar: bool = False) -> Any:
    global _DECLARACAO, _SELO_DA_DECLARACAO
    selo = _selo_da_declaracao()
    if _DECLARACAO is None or recarregar or selo != _SELO_DA_DECLARACAO:
        try:
            perfil._com_o_src()
            from hefesto_dualsense4unix.utils.maquina import carregar_maquina

            _DECLARACAO, _SELO_DA_DECLARACAO = carregar_maquina(), selo
        except Exception:
            return None
    return _DECLARACAO


PASTAS_DO_SELO = ("/sys/bus/usb/devices", "/sys/class/bluetooth", "/sys/class/net")

_SELO_DO_BARRAMENTO: list[object] = [None]


def _selo_do_barramento() -> frozenset[tuple[str, int]]:
    nomes: set[tuple[str, int]] = set()
    for pasta in PASTAS_DO_SELO:
        with contextlib.suppress(OSError), os.scandir(pasta) as dentro:
            nomes.update((no.path, no.inode()) for no in dentro)
    return frozenset(nomes)


def _mesa_do_radio(recarregar: bool = False) -> Any:
    global _MESA_DO_RADIO
    if not recarregar:
        selo = _selo_do_barramento()
        if selo != _SELO_DO_BARRAMENTO[0]:
            _SELO_DO_BARRAMENTO[0] = selo
            em_fundo.esquecer("mesa-do-gesto")
        em_fundo.em_fundo("mesa-do-gesto", lambda: _mesa_do_radio(recarregar=True),
                          0.0 if em_fundo.lido("mesa-do-gesto") is None else math.inf)
    else:
        _ler_o_censo_agora()
        try:
            perfil._com_o_src()
            from hefesto_dualsense4unix.integrations import mesa_de_radio

            _MESA_DO_RADIO = mesa_de_radio.ler_a_mesa()
        except Exception:
            return None
    return _MESA_DO_RADIO


def _dongles(recarregar: bool = False) -> Any:
    global _DONGLES
    if _DONGLES is None or recarregar:
        try:
            perfil._com_o_src()
            from hefesto_dualsense4unix.integrations.apelido_do_dongle import (
                ler_os_dongles,
            )

            _DONGLES = tuple(ler_os_dongles())
        except Exception:
            return None
    return _DONGLES


_CENSO: Any = None


def _censo(recarregar: bool = False) -> Any:
    if recarregar:
        return _ler_o_censo_agora()
    if _CENSO is None:
        em_fundo.em_fundo("censo", _ler_o_censo_agora, 0.0)
    return _CENSO


def _logica_do_mapa() -> Any:
    global _LOGICA
    if _LOGICA is None:
        perfil._com_o_src()
        from hefesto_dualsense4unix.interface.logica_do_mapa import LogicaDoMapa
        from hefesto_dualsense4unix.utils.maquina import MapaDaMesa

        declarada = _declaracao()
        mapa = getattr(declarada, "mapa", None) or MapaDaMesa()
        _LOGICA = LogicaDoMapa(mapa)
    return _LOGICA


_LOGICA: Any = None


def esquecer_o_rascunho_do_mapa() -> None:
    global _LOGICA
    _LOGICA = None
    _reler_a_declaracao()


def _chave_do_radio(r: Any) -> str:
    return f"{getattr(r, 'vid', '')}:{getattr(r, 'pid', '')}"


PRIMEIRO_NA_PERGUNTA = "wifi"


def _tipos_de_radio() -> tuple[dict[str, str], dict[str, str]]:
    respostas = (*sorted(TIPOS_DE_RADIO, key=lambda t: t[0] != PRIMEIRO_NA_PERGUNTA),
                 RESPOSTA_NAO_SEI)
    return {rotulo: ident for ident, rotulo in respostas}, dict(respostas)


def _a_pergunta() -> str:
    try:
        perfil._com_o_src()
        from hefesto_dualsense4unix.interface.conexoes import PERGUNTA_DO_VIZINHO

        return PERGUNTA_DO_VIZINHO
    except Exception:
        return ""


_SUGESTAO_DO_KERNEL: dict[str, str] = {
    "Câmera": "Webcam",
    "Áudio": "Caixa de som",
}


def _lido_do_kernel(no: str) -> str:
    try:
        perfil._com_o_src()
        from hefesto_dualsense4unix.integrations.censo_do_barramento import GRAU_LIDO
    except Exception:
        return ""
    censo = _censo()
    aparelho = censo.aparelho(no) if censo is not None and no else None
    if aparelho is None or getattr(aparelho, "grau", "") != GRAU_LIDO:
        return ""
    return str(getattr(aparelho, "especie", "") or "")


def _produto_do_no(no: str) -> str:
    censo = _censo()
    aparelho = censo.aparelho(no) if censo is not None and no else None
    return str(getattr(aparelho, "produto", "") or "").strip()


def _e_um_receptor(no: str) -> bool:
    censo = _censo()
    aparelho = censo.aparelho(no) if censo is not None and no else None
    return bool(getattr(aparelho, "receptor", False))


def _sugestao_do_vizinho(no: str, rotulos: Any) -> str:
    lido = _lido_do_kernel(no)
    if not lido:
        return ""
    if lido in rotulos:
        return lido
    equivale = _SUGESTAO_DO_KERNEL.get(lido, "")
    return equivale if equivale in rotulos else ""


def _moldura_da_pergunta(pergunta: str) -> tuple[str, str]:
    inicio = 0
    while inicio < len(pergunta) and not pergunta[inicio].isalnum():
        inicio += 1
    fim = len(pergunta)
    while fim > inicio and not pergunta[fim - 1].isalnum():
        fim -= 1
    return pergunta[:inicio], pergunta[fim:]


def _pergunta_sugerida(palavra: str, pergunta: str) -> str:
    abre, fecha = _moldura_da_pergunta(pergunta)
    return f"{abre}{palavra}{fecha}"


def _perguntas_sugeridas() -> frozenset[str]:
    pergunta = _a_pergunta()
    para_id, _ = _tipos_de_radio()
    return frozenset(_pergunta_sugerida(r, pergunta) for r in para_id)


def _mesa_declarada(declaracao: Any) -> dict[str, Any]:
    try:
        mesa = declaracao.mesa
        return {"altura_da_antena": mesa.altura_da_antena,
                "linha_de_visada": mesa.linha_de_visada}
    except Exception:
        return {}


_ID_NAO_SEI = "nao_sei"


def _sala_na_tela(declaracao: Any) -> dict[str, str]:
    mesa = _mesa_declarada(declaracao)
    fora: dict[str, str] = {}
    for campo, chave in (("sala-altura", "altura_da_antena"),
                         ("sala-visada", "linha_de_visada")):
        if chave not in mesa:
            continue
        valor = mesa.get(chave)
        fora[campo] = "" if valor is None else str(valor)
    return fora


def _radios_declarados(declaracao: Any) -> dict[str, str]:
    try:
        return {str(k): str(v.tipo or "")
                for k, v in (declaracao.mesa.radios or {}).items()}
    except Exception:
        return {}


def _mic_declarado(declaracao: Any, uniq: str) -> bool:
    try:
        chave = _so_hex(uniq)
        declarado = (declaracao.controles or {}).get(chave)
        return getattr(declarado, "microfone", None) is not False
    except Exception:
        return True


def _so_hex(uniq: str) -> str:
    return norm_mac(uniq) or ""


def _dispensadas_do_disco(declaracao: Any) -> None:
    global _DISPENSADAS
    with contextlib.suppress(Exception):
        _DISPENSADAS = {
            str(k): str(v.arranjo or "")
            for k, v in (declaracao.mesa.ordens_dispensadas or {}).items()}


def _reler_a_declaracao() -> Any:
    return _declaracao(recarregar=True)


def _conferencias() -> list[Any]:
    return list(em_fundo.em_fundo("conferencias", _ler_as_conferencias, CONFERENCIAS_S) or [])


def _ler_as_conferencias() -> list[Any]:
    try:
        perfil._com_o_src()
        from hefesto_dualsense4unix.integrations import exame_da_mesa

        itens = []
        for fn in ("energia_do_radio", "energia_das_portas", "suporte_ao_controle"):
            f = getattr(exame_da_mesa, fn, None)
            if f is None:
                continue
            try:
                r = f()
            except Exception:
                continue
            for it in (r if isinstance(r, (list, tuple)) else [r]):
                if it is not None:
                    itens.append(it)
        return itens
    except Exception:
        return []


def _pedir_o_exame_de_entrada() -> None:
    global _EXAME_PEDIDO
    if _EXAME_PEDIDO:
        return
    _EXAME_PEDIDO = True

    def correr() -> None:
        with _EXAME_NO_AR, contextlib.suppress(Exception):
            _correr_o_exame_completo()

    fios.soltar("hefesto-exame-de-entrada", correr)


@ao_abrir("08-conexoes.html")
def _a_aba_abriu() -> None:
    global _EXAME_PEDIDO, _LOGICA
    em_fundo.esquecer("bluez")
    _LOGICA = None
    _EXAME_PEDIDO = False


def _ordem_calada(ordem: Any) -> bool:
    if ordem is None:
        return False
    arranjo = str(getattr(ordem, "arranjo", "") or "")
    return bool(arranjo) and _DISPENSADAS.get(str(ordem.chave)) == arranjo


def _itens_da_tela() -> list[Any]:
    conferidas = _conferencias()
    vistas = {getattr(i, "chave", "") for i in conferidas}
    for item in _EXTRAS:
        chave = getattr(item, "chave", "")
        if chave in vistas:
            continue
        if chave == CHAVE_DA_LEITURA and _o_aviso_do_grab(_ULTIMO_ESTADO) is None:
            continue
        conferidas.append(item)
    return sorted(conferidas, key=lambda i: getattr(i, "ordem", None) is None)


ENDERECO_DO_VEREDITO = {
    "certo": "veredito-certo",
    "atencao": "veredito-atencao",
    "problema": "veredito-problema",
    "nao_sei": "veredito-nao-sei",
}


def _veredito_do_exame(vivos: list[Any]) -> dict[str, Any]:
    try:
        perfil._com_o_src()
        from hefesto_dualsense4unix.app.actions.config.secao_exame import (
            contagens_do_cabecalho,
            o_mais_grave,
        )
        from hefesto_dualsense4unix.integrations.exame_da_mesa import veredito
        from hefesto_dualsense4unix.integrations.ordens_da_mesa import (
            cabecalho,
            ordens_caladas,
            ordens_novas,
        )
    except Exception:
        return {}
    todas = [o for i in vivos if (o := getattr(i, "ordem", None)) is not None]
    novas = ordens_novas(todas, _DISPENSADAS)
    caladas = ordens_caladas(todas, _DISPENSADAS)
    conferidas, sem_resposta = contagens_do_cabecalho(vivos)
    topo = cabecalho(
        ordens=novas,
        conferidas=conferidas,
        sem_resposta=sem_resposta,
        dispensadas=len(caladas),
    )
    mudas = {o.chave for o in caladas}
    falantes = [
        i for i in vivos
        if (o := getattr(i, "ordem", None)) is None or o.chave not in mudas
    ]
    estado = o_mais_grave(veredito(falantes), topo.estado)
    frase = topo.texto if estado == topo.estado else _frase_do_selo(estado)
    if not frase:
        return {}
    return {
        "veredito": frase,
        **{
            endereco: (estado if estado == qual else "")
            for qual, endereco in ENDERECO_DO_VEREDITO.items()
        },
    }


def _frase_do_selo(estado: str) -> str:
    with contextlib.suppress(Exception):
        perfil._com_o_src()
        from hefesto_dualsense4unix.app.actions.config.secao_exame import FRASE_DO_SELO

        return str(FRASE_DO_SELO.get(estado, ""))
    return ""


def _a_entrada_na_frase(numero: str, *, em: bool = False, maiuscula: bool = False) -> str:
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations.entrada_a_entrada import nome_da_entrada
    from hefesto_dualsense4unix.utils.rotulo_da_entrada import com_artigo, na_frase

    declaracao = _declaracao()
    nome = (nome_da_entrada(numero, maquina=declaracao)
            if getattr(declaracao, "mapa", None) is not None else None)
    return com_artigo(na_frase(numero, nome), em=em, maiuscula=maiuscula)


def _a_entrada_do_caminho(caminho: str) -> str:
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations import mapa_das_portas

    mapa = getattr(_declaracao(), "mapa", None)
    if mapa is None or not caminho:
        return ""
    return str(mapa_das_portas.porta_de(mapa, caminho) or "")


def _a_entrada_de_quem_ocupa(cena: dict[str, Any], quem: str) -> str:
    caminho = next((str(p.get("caminho") or "") for p in cena.get("portas", ())
                    if p.get("ocupa") == quem), "")
    return _a_entrada_do_caminho(caminho)


def _a_ordem_na_tela(ordem: Any) -> tuple[str, str]:
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations import mapa_das_portas
    from hefesto_dualsense4unix.integrations.entrada_a_entrada import rotulo_do_numero
    from hefesto_dualsense4unix.interface.conexoes import TRACO

    destino = str(getattr(ordem, "destino", "") or "")
    if not destino:
        return "", ""
    caminho = str(getattr(getattr(ordem, "alvo", None), "caminho", "") or "")
    declaracao = _declaracao()
    mapa = getattr(declaracao, "mapa", None)
    numero = mapa_das_portas.porta_de(mapa, caminho) if mapa is not None else None
    a_declarada = declaracao if mapa is not None else None
    de = rotulo_do_numero(numero or "", maquina=a_declarada) or caminho or TRACO
    return de, rotulo_do_numero(destino, maquina=a_declarada) or destino


def _dbm(valor: object) -> int | None:
    return valor if isinstance(valor, int) and not isinstance(valor, bool) else None


def _o_movimento_da_central(cena: dict[str, Any] | None) -> Any:
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations import ar_do_adaptador, dicas_da_conexao

    proposta = (cena or {}).get("proposta") or {}
    aparelhos = (cena or {}).get("aparelhos") or ()
    lugares = {str(lug.get("id")): lug for lug in (cena or {}).get("lugares") or ()
               if lug.get("sabido", True)}
    ap = next((a for a in aparelhos if a.get("id") == proposta.get("controle")), None)
    para = lugares.get(str(proposta.get("destino") or ""))
    de = lugares.get(str(ap.get("lugar") or "")) if ap is not None else None
    if ap is None or para is None or de is None or proposta.get("pelo_ruido"):
        return None
    evitados = _evitados_do_lugar(cena or {}, str(de["id"]))
    bons = None if evitados is None else ar_do_adaptador.CANAIS_DO_BT - len(evitados)
    jogador = ap.get("jogador")
    return dicas_da_conexao.Movimento(
        controle=str(ap["id"]),
        jogador=jogador if isinstance(jogador, int) and not isinstance(jogador, bool) else None,
        nome_do_controle=nome_na_conexoes(ap),
        de_id=str(de["id"]), de_nome=_titulo_do_lugar(de),
        para_id=str(para["id"]), para_nome=_titulo_do_lugar(para),
        controles_no_de=sum(1 for a in aparelhos
                            if a.get("lugar") == de.get("id") and a.get("tipo") == "controle"),
        bons=bons,
        sufocado=bons is not None
        and ar_do_adaptador.nivel_dos_canais(bons) == ar_do_adaptador.NIVEL_ENGASGA,
        pelo_sinal=bool(proposta.get("pelo_sinal")),
        sinal_aqui=_dbm(proposta.get("sinal_aqui")), sinal_la=_dbm(proposta.get("sinal_la")))


def _perto_de(lug: dict[str, Any]) -> str:
    entrada = str(lug.get("entrada") or "")
    if entrada.startswith("Entrada "):
        return f"da {entrada}"
    nome = _titulo_do_lugar(lug)
    return f"do adaptador {nome}" if nome and nome != DENTRO_DA_MAQUINA else ""


def _as_dicas_do_pedido(cena: dict[str, Any] | None) -> list[Any]:
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations import dicas_da_conexao

    lugares = {str(lug.get("id")): lug for lug in (cena or {}).get("lugares") or ()}
    return [dicas_da_conexao.dica_do_pedido(
        str(x["aparelho"]), str(x["nome"]), _perto_de(lugares[str(x["lugar"])]), str(x["lugar"]))
        for x in (cena or {}).get("pedindo") or () if str(x.get("lugar")) in lugares]


def _a_dica_do_wifi(cena: dict[str, Any] | None) -> list[Any]:
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations import dicas_da_conexao

    saida = []
    vizinhos = list((cena or {}).get("vizinhos") or ())
    for i, rede in enumerate((cena or {}).get("wifi") or ()):
        quem = _id_da_rede(rede, _o_vizinho_da_rede(rede, vizinhos), i)
        usb3 = _usb_da_porta(cena or {}, quem) == "3.0"
        selo, nota, _dica = _a_saude_do_wifi(rede, usb3)
        if selo is None:
            continue
        nivel = (dicas_da_conexao.AJUSTE if selo.nivel == "sofrendo" else dicas_da_conexao.NOTA)
        saida.append(dicas_da_conexao.dica_do_wifi(
            selo.texto, bool(nota), DICA_DO_USB_3_NO_2_4, nivel,
            entrada=_a_entrada_de_quem_ocupa(cena or {}, quem)))
    return saida


def _a_dica_do_receptor(cena: dict[str, Any] | None) -> list[Any]:
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations import dicas_da_conexao

    saida = []
    for viz in (cena or {}).get("vizinhos") or ():
        if not viz.get("receptor"):
            continue
        tipo = str(viz.get("tipo") or viz.get("sugestao_tipo") or "")
        selo = receptor_sem_fio.selo_da_saude(viz.get("saude"), tipo)
        if selo is not None and selo[0] == "sofrendo":
            saida.append(dicas_da_conexao.dica_do_receptor(
                tipo, selo[1], selo[2],
                entrada=_a_entrada_de_quem_ocupa(cena or {}, str(viz.get("id") or ""))))
    return saida


def _a_dica_do_cabo(cena: dict[str, Any] | None) -> list[Any]:
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations import dicas_da_conexao

    return [dicas_da_conexao.dica_do_cabo_em_espera(str(x["instancia"]), str(x["motivo"]))
            for x in (cena or {}).get("cabos_esperando") or ()]


def _a_cura(texto: str) -> str:
    if not texto.strip():
        return ""
    perfil._com_o_src()
    from hefesto_dualsense4unix.app.actions.config.secao_exame import PREFIXO_DA_CURA

    return PREFIXO_DA_CURA + texto.strip()


def _o_painel_das_dicas(vivos: list[Any], cena: dict[str, Any] | None) -> Any:
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations import dicas_da_conexao as dicas

    cartoes: list[Any] = list(_as_dicas_do_pedido(cena)) + _a_dica_do_cabo(cena)
    certos: list[str] = []
    movimento = _o_movimento_da_central(cena)
    if movimento is not None:
        cartoes.append(dicas.dica_do_movimento(movimento))
    cartoes += _a_dica_do_wifi(cena)
    cartoes += _a_dica_do_receptor(cena)
    for slot, item in enumerate(vivos):
        estado = str(getattr(item, "estado", "") or "")
        chave = str(getattr(item, "chave", "") or "")
        ordem = getattr(item, "ordem", None)
        if estado == "certo":
            certos.append(dicas.o_que_esta_certo(chave, str(getattr(item, "rotulo", "") or "")))
        elif ordem is not None:
            de, para = _a_ordem_na_tela(ordem)
            cartoes.append(dicas.dica_da_ordem(
                ordem, estado, slot=slot, calada=_ordem_calada(ordem), de=de, para=para,
                cura=_a_cura(str(getattr(ordem, "acao", "") or "")),
                dica_de_ignorar=DICA_DO_IGNORAR, dica_de_voltar=DICA_DO_DESFAZER,
                entrada=_a_entrada_do_caminho(
                    str(getattr(getattr(ordem, "alvo", None), "caminho", "") or ""))))
        else:
            cartoes.append(dicas.dica_da_conferencia(
                chave, str(getattr(item, "rotulo", "") or ""), estado,
                str(getattr(item, "porque", "") or ""),
                cura=_a_cura(str(getattr(item, "cura", "") or ""))))
    return dicas.montar(cartoes, certos)


def _html_das_dicas(vivos: list[Any] | None = None, cena: dict[str, Any] | None = None) -> str:
    from hefesto_dualsense4unix.interface.conexoes import html_das_dicas

    if vivos is None:
        vivos = [_ItemDeOrdem(o) for o in _ORDENS_NA_TELA if o is not None]
    return html_das_dicas(_o_painel_das_dicas(vivos, cena), icone_da_dica)


@_dataclasses.dataclass(frozen=True)
class _ItemDeOrdem:
    ordem: Any
    estado: str = "atencao"
    chave: str = ""
    rotulo: str = ""
    porque: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "chave", str(getattr(self.ordem, "chave", "")))


def _monta() -> Any:
    import sys

    from hefesto_dualsense4unix.interface import onde as _onde

    sys.modules.setdefault("onde", _onde)
    from hefesto_dualsense4unix.interface import monta

    return monta


def _leitura_das_ordens_da_maquina(declaracao: Any) -> Any:
    from hefesto_dualsense4unix.app.actions.config.secao_exame import leitura_das_ordens
    from hefesto_dualsense4unix.integrations import exame_da_mesa

    if declaracao is None:
        return exame_da_mesa.leitura_do_sistema

    return lambda: leitura_das_ordens(declaracao)


def _ensaio() -> Any:
    censo = _censo()
    if censo is None:
        return None
    perfil._com_o_src()
    from hefesto_dualsense4unix.interface.logica_do_mapa import ensaio_do_rascunho

    with contextlib.suppress(Exception):
        return ensaio_do_rascunho(_logica_do_mapa(), censo)
    return None


PALAVRA_DA_CONTA = {0: "nada", 1: "uma coisa", 2: "duas coisas", 3: "três coisas",
                    4: "quatro coisas", 5: "cinco coisas"}

ROTULO_DA_CONTA = "Sem conferir neste desenho:"


def palavra_da_conta(quantas: int) -> str:
    return PALAVRA_DA_CONTA.get(int(quantas), str(int(quantas)))


def _confissao_do_mapa() -> dict[str, str]:
    ensaio = _ensaio()
    if ensaio is None:
        return {}
    try:
        perfil._com_o_src()
        from hefesto_dualsense4unix.interface.logica_do_mapa import (
            confissao_do_desenho,
        )

        itens = tuple(confissao_do_desenho(ensaio))
    except Exception:
        return {}
    if not itens:
        return {"confissao-nada": "sim", "confissao-conta": palavra_da_conta(0)}
    return {"confissao-nada": "",
            "confissao-conta": palavra_da_conta(len(itens))}


def _html_do_mapa() -> str:
    perfil._com_o_src()
    from hefesto_dualsense4unix.interface import conexoes as _tela
    from hefesto_dualsense4unix.interface import logica_do_mapa as mm

    logica = _logica_do_mapa()
    ensaio = _ensaio()

    def veredito_de(numero: str, esticada: bool) -> tuple[str, str, str]:
        if ensaio is None:
            return "", "", ""
        v = mm.veredito_do_quadrado(ensaio, numero, logica.escolhido)
        return ("", "", "") if v is None else (v.v, v.texto, v.porque)

    quem_esta: dict[str, tuple[str, str]] = {}
    censo = _censo()
    por_caminho = {a.nome_do_kernel: a for a in (censo.conectados() if censo else ())}
    for numero, porta in logica.portas.items():
        caminho = str(porta.get("caminho") or "")
        if not caminho:
            continue
        achado = por_caminho.get(caminho)
        quem_esta[numero] = (achado.especie if achado else caminho, caminho)

    extensoes = {str(p.get("filha_de")): n
                 for n, p in logica.portas.items() if p.get("filha_de")}

    return _tela.html_do_mapa(
        [{"nome": f["nome"], "portas": f["portas"]} for f in logica.faces],
        quem_esta=quem_esta,
        extensoes=extensoes,
        veredito_de=veredito_de,
        rotulos={"vazia": mm.ROTULO_VAZIA,
                 "por_extensao": mm.ROTULO_POR_EXTENSAO,
                 "nova_entrada": mm.ROTULO_NOVA_ENTRADA},
        dicas={"nova_entrada": _tela.DICA_NOVA_ENTRADA},
        nomes={n: str(p["nome"]) for n, p in logica.portas.items()
               if p.get("filha_de") and p.get("nome")},
        nomes_das_entradas={n: str(p["nome"]) for n, p in logica.portas.items()
                            if not p.get("filha_de") and p.get("nome")},
        pergunta={"aberta": logica.perguntando_o_hub,
                  "entradas": logica.entradas_para_o_hub()})


def _html_dos_aparelhos() -> str:
    perfil._com_o_src()
    from hefesto_dualsense4unix.interface import logica_do_mapa as mm
    from hefesto_dualsense4unix.interface.conexoes import _e

    censo = _censo()
    if censo is None:
        return ""
    logica = _logica_do_mapa()
    onde_esta = {str(p.get("caminho")): n for n, p in logica.portas.items()
                 if p.get("caminho")}
    fora = []
    for a in mm.aparelhos_para_colocar(censo):
        caminho = a.nome_do_kernel
        em = onde_esta.get(caminho, "")
        dica = (mm.DICA_JA_COLOCADO.format(onde=_a_entrada_na_frase(em, em=True))
                if em else "")
        aceso = " on" if logica.escolhido == caminho else ""
        fora.append(
            f'          <button class="mm-ap{aceso}" data-gesto="escolher-aparelho" '
            f'data-caminho="{_e(caminho)}" data-dica="{_e(dica)}">{_e(a.especie)}'
            f'<span class="pt">·</span><code>{_e(caminho)}</code></button>')
    return "\n".join(fora)


_FACE_DO_EXTERNO = ("cross", "circle", "square", "triangle")


def a_declaracao_do_externo(entrada: dict[str, Any],
                            declaracao: Any = None) -> dict[str, str]:
    vazio = {"cor": "", "cor_nome": "", "botoes": ""}
    try:
        from hefesto_dualsense4unix.app.actions.external_controllers import (
            chave_de_maquina,
        )
        from hefesto_dualsense4unix.integrations.cor_do_plastico import nome_do_aparelho
        from hefesto_dualsense4unix.interface import mesa_viva

        chave = chave_de_maquina(entrada)
        if not chave:
            return vazio
        cor = mesa_viva.cor_declarada(chave, declaracao)
        familia = mesa_viva.familia_dos_botoes(chave, declaracao)
        if cor is None:
            return {**vazio, "botoes": familia}
        slug, nome = mesa_viva.CORES.get(
            str(cor.codigo), (str(cor.id or ""), ""))
        return {"cor": _hex_do_plastico(slug),
                "cor_nome": nome or nome_do_aparelho(cor), "botoes": familia}
    except Exception:
        return vazio


def marcas_do_externo(entrada: dict[str, Any], elemento: str) -> tuple[str, str]:
    a_declaracao = a_declaracao_do_externo(entrada)
    atributos = ""
    if a_declaracao["cor"]:
        from hefesto_dualsense4unix.integrations.cor_do_plastico import tom_para_a_borda

        tom = tom_para_a_borda(a_declaracao["cor"])
        atributos = (f' style="--plastico:{tom};border-color:var(--plastico)" '
                     f'data-dica="{html.escape(a_declaracao["cor_nome"], quote=True)}"')
    botoes = ""
    if a_declaracao["botoes"]:
        from hefesto_dualsense4unix.interface import mesa_viva

        letras = mesa_viva.LETRAS_DA_FACE[a_declaracao["botoes"]]
        texto = " ".join(letras[b] for b in _FACE_DO_EXTERNO)
        dica = "Botões declarados"
        botoes = (f'<{elemento} class="ext-botoes" data-botoes="{a_declaracao["botoes"]}" '
                  f'data-dica="{dica}">{texto}</{elemento}>')
    return atributos, botoes


_MODOS_DO_EXTERNO = (("xinput", "XInput"), ("dinput", "DInput"), ("switch", "Switch"))
_FAMILIAS_DO_EXTERNO = ("xbox", "nintendo")
GESTOS_DO_EXTERNO = {"modo": "externo-modo", "botoes": "externo-botoes",
                     "cor": "externo-cor"}
ROTULO_DA_CHAVE_DO_EXTERNO = "Chave"


def _nomes_de_cor_do_externo() -> list[str]:
    from hefesto_dualsense4unix.integrations.cor_do_plastico import NOMES_DE_FABRICA

    return list(dict.fromkeys(NOMES_DE_FABRICA.values()))


def _lista_do_externo(gesto: str, quem: str, titulo: str, vazio: str,
                      opcoes: list[tuple[str, str]], atual: str) -> str:
    itens = [("", vazio), *opcoes]
    if atual and atual not in {v for v, _ in itens}:
        itens.append((atual, atual))
    miolo = "".join(
        f'<option value="{html.escape(v, quote=True)}"'
        f'{" selected" if v == atual else ""}>{html.escape(r)}</option>'
        for v, r in itens)
    dono = html.escape(quem, quote=True)
    return (f'<select class="pronto" data-gesto="{gesto}" data-externo="{dono}" '
            f'data-dica="{html.escape(titulo, quote=True)}">{miolo}</select>')


def declaracao_do_externo_para_editar(entrada: dict[str, Any]) -> str:
    try:
        from hefesto_dualsense4unix.app.actions.external_controllers import (
            chave_de_maquina,
        )
        from hefesto_dualsense4unix.interface import mesa_viva

        chave = chave_de_maquina(entrada)
        if not chave:
            return ""
        quem = str(entrada.get("identity") or entrada.get("uniq") or "")
        declarado = mesa_viva._declarado(chave)
        modo = str(getattr(declarado, "modo", None) or "")
        botoes = str(getattr(declarado, "botoes", None) or "")
        cor = str(getattr(declarado, "cor", None) or "").strip()
        letras = mesa_viva.LETRAS_DA_FACE
        familias = [(f, " ".join(letras[f][b] for b in _FACE_DO_EXTERNO))
                    for f in _FAMILIAS_DO_EXTERNO]
        cores = [(n, n) for n in _nomes_de_cor_do_externo()]
    except Exception:
        return ""
    return (
        '<span class="ext-declara">'
        + _lista_do_externo(GESTOS_DO_EXTERNO["modo"], quem,
                            "Chave do controle: só muda o que a tela mostra",
                            ROTULO_DA_CHAVE_DO_EXTERNO, list(_MODOS_DO_EXTERNO), modo)
        + _lista_do_externo(GESTOS_DO_EXTERNO["botoes"], quem,
                            "Desenho dos botões: nada é remapeado no controle",
                            "Botões", familias, botoes)
        + _lista_do_externo(GESTOS_DO_EXTERNO["cor"], quem,
                            "Cor do controle na tela", "Cor", cores, cor)
        + "</span>")


SIMBOLO_DO_EXTERNO = {_marcas.MARCA_XBOX: "ext-xbox", _marcas.MARCA_8BITDO: "ext-8bitdo"}
SIMBOLO_DO_PRO = "ext-pro"
SIMBOLO_GENERICO = "ext-generico"


def simbolo_do_externo(entrada: dict[str, Any]) -> str:
    from hefesto_dualsense4unix.app.actions.external_controllers import (
        brand_of,
        friendly_type,
    )

    marca = brand_of(entrada)
    if marca == _marcas.MARCA_NINTENDO and friendly_type(entrada).startswith("Pro Controller"):
        return SIMBOLO_DO_PRO
    return SIMBOLO_DO_EXTERNO.get(marca, SIMBOLO_GENERICO)


def desenho_do_externo(entrada: dict[str, Any]) -> str:
    from hefesto_dualsense4unix.app.actions.external_controllers import friendly_type

    modelo = html.escape(friendly_type(entrada), quote=True)
    return (f'<span class="ext-desenho" data-dica="{modelo}" role="img" aria-label="{modelo}">'
            f'<svg aria-hidden="true"><use href="#{simbolo_do_externo(entrada)}"/></svg></span>')


PRAZO_DO_AGORA_DAS_EXTENSOES_S = 1.0
VALIDADE_DO_AGORA_DAS_EXTENSOES_S = 2.0


def _ler_o_agora_das_extensoes() -> list[tuple[str, dict[str, Any]]]:
    from hefesto_dualsense4unix.integrations.bluez_dbus import a_suite_esta_rodando

    if a_suite_esta_rodando():
        return []
    from hefesto_dualsense4unix.app import ipc_bridge
    from hefesto_dualsense4unix.mods.instalador import (
        InstalacaoRecusadaError,
        Lugares,
        ler_registro,
    )
    from hefesto_dualsense4unix.mods.manifesto import (
        PERMISSOES_DO_ESTADO,
        ManifestoRecusadoError,
        ler_manifesto,
    )

    lg = Lugares.do_xdg()
    try:
        registro = ler_registro(lg.registro)
    except (InstalacaoRecusadaError, OSError):
        registro = {}
    saida: list[tuple[str, dict[str, Any]]] = []
    for mod_id, entrada in sorted(registro.items()):
        if not entrada.ligada:
            continue
        try:
            manifesto = ler_manifesto(lg.codigo / mod_id, exigir_api=False)
        except (ManifestoRecusadoError, OSError):
            manifesto = None
        if manifesto is None or not set(PERMISSOES_DO_ESTADO) & set(manifesto.permissoes):
            continue
        corpo = ipc_bridge._corpo_do_daemon(
            "mods.agora", {"mod": mod_id}, timeout=PRAZO_DO_AGORA_DAS_EXTENSOES_S)
        if isinstance(corpo, dict):
            saida.append((manifesto.nome, corpo))
    return saida


def html_do_agora_das_extensoes(lidos: list[tuple[str, dict[str, Any]]]) -> str:
    from hefesto_dualsense4unix.interface import desenho_da_experimental as exp

    linhas: list[str] = []
    for nome, estado in lidos:
        via = f'<span class="ext-via">via {html.escape(nome)}</span>'
        for c in exp.itens_do_estado(estado, "conexoes"):
            est = str(c.get("estado") or "ligado")
            if est == "desligado":
                continue
            motivo = c.get("motivo")
            dica = (f' data-dica="{html.escape(motivo, quote=True)}"'
                    if isinstance(motivo, str) and motivo else "")
            desenho = exp.ICONE_DO_TRANSPORTE.get(str(c.get("transporte")),
                                                  exp.ICONE_DO_TRANSPORTE["local"])
            linhas.append(
                f'<div class="ext-linha ext-acessorio"{dica}>'
                f'{exp.icone_html(desenho, exp.COR_DO_ESTADO.get(est, "mudo"))}'
                f'<span class="ext-nome">{html.escape(str(c.get("tipo") or c.get("id") or ""))}'
                f"</span>{exp.estado_html(est)}{via}</div>")
        for a in exp.itens_do_estado(estado, "aparelhos"):
            if jogador_do_cartao(a) is not None:
                continue
            est = str(a.get("estado") or "ligado")
            cor = "acessorio" if est == "ligado" else exp.COR_DO_ESTADO.get(est, "mudo")
            linhas.append(
                f'<div class="ext-linha ext-acessorio">{exp.icone_html(exp.ICONE_DO_APARELHO, cor)}'
                f'<span class="ext-nome">{html.escape(str(a.get("nome") or ""))}</span>'
                f"{exp.estado_html(est)}{exp.bateria_html(a.get('bateria'))}{via}</div>")
    return "".join(linhas)


_CARTAO_DO_JOGADOR = re.compile(r"jogador-([1-9]\d*)")


def jogador_do_cartao(aparelho: dict[str, Any]) -> int | None:
    m = _CARTAO_DO_JOGADOR.fullmatch(str(aparelho.get("id") or ""))
    return int(m.group(1)) if m else None


def hapticas_por_jogador(lidos: list[tuple[str, dict[str, Any]]]) -> dict[int, bool]:
    from hefesto_dualsense4unix.interface import desenho_da_experimental as exp

    saida: dict[int, bool] = {}
    for _nome, estado in lidos:
        for a in exp.itens_do_estado(estado, "aparelhos"):
            jogador = jogador_do_cartao(a)
            if jogador is not None:
                saida[jogador] = saida.get(jogador, False) or exp.como_esta(a).ativo
    return saida


def _lidos_das_extensoes() -> list[tuple[str, dict[str, Any]]]:
    return list(em_fundo.em_fundo("agora-das-extensoes", lambda: _ler_o_agora_das_extensoes(),
                                  VALIDADE_DO_AGORA_DAS_EXTENSOES_S) or [])


def _html_dos_externos(ctx: Contexto) -> str:
    if not ctx.externos:
        return ""
    from hefesto_dualsense4unix.app.actions.external_controllers import (
        nintendo_bt_warning,
    )
    from hefesto_dualsense4unix.app.actions.home_actions import (
        _format_external_subtitle,
        _format_external_title,
        externos_na_mesa,
    )
    def _e(x: object) -> str:
        return html.escape(str(x), quote=True)

    fora = []
    for entrada in externos_na_mesa(None, ctx.externos):
        aviso = nintendo_bt_warning(entrada)
        linha_do_aviso = (f'<span class="ext-aviso">{_e(aviso)}</span>'
                          if aviso else "")
        da_borda, botoes = marcas_do_externo(entrada, "span")
        declara = declaracao_do_externo_para_editar(entrada)
        fora.append(
            f'<div class="ext-linha"{" data-larga" if aviso else ""}{da_borda}>'
            f'{desenho_do_externo(entrada)}'
            f'<span class="ext-nome">{_e(_format_external_title(entrada))}</span>'
            f'<span class="ext-via" data-dica="{_e(_format_external_subtitle(entrada))}">'
            f'{_e(_format_external_subtitle(entrada))}</span>'
            f'{linha_do_aviso}{botoes}{declara}</div>')
    return "".join(fora)


SEM_NOME = "Sem nome"

RENOMEAR_DICA = (
    "Duplo clique para dar um nome a este adaptador — «Sala», «Extra». "
    "O resto da tela passa a usá-lo."
)


def _cor_desconhecida() -> str:
    from hefesto_dualsense4unix.interface import mesa_viva

    return mesa_viva.COR_DESCONHECIDA


def rotulo_do_controle(c: Any, completo: bool = True) -> str:
    marca = 'Sony <span class="pt">•</span> ' if completo else ""
    jogador = f'Player {c["jogador"]}' if completo else f'P{c["jogador"]}'
    return f'{marca}{jogador} <span class="pt">•</span> {rotulo_curto_do_controle(c)}'


def rotulo_curto_do_controle(c: Any) -> str:
    nome = str(c.get("nome") or "")
    plastico = (f'{html.escape(nome, quote=False)} <span class="pt">•</span> '
                if nome and nome != _cor_desconhecida() else "")
    return f'{plastico}{html.escape(str(c.get("via") or ""), quote=False)}'


FALA_DO_BOTAO_DO_MIC = {
    True: "O computador inteiro",
    False: "Só este controle",
}


def escopo_do_botao_do_mic(estado: Any) -> str:
    valor = (estado or {}).get("mic_button_toggles_system")
    return "" if valor is None else FALA_DO_BOTAO_DO_MIC[bool(valor)]


def _texto_da_bateria(bruto: Any) -> str:
    perfil._com_o_src()
    from hefesto_dualsense4unix.interface.conexoes import Controle

    n = int(bruto) if isinstance(bruto, int | float) else None
    return Controle(uniq="", jogador=0, via="", bateria=n).texto_da_bateria


def _hex_do_plastico(slug: str) -> str:
    if not slug:
        return ""
    try:
        import monta

        cor = str(monta.cor_da_zona(slug))
    except Exception:
        return ""
    return cor if re.fullmatch(r"#[0-9a-fA-F]{6}", cor) else ""


def colorway_do_controle(m: Any) -> str:
    return str(m.get("cor") or "")


TODOS_NA_TELA = "todos"


def _pref_do_alvo(ctx: Contexto) -> str:
    st = ctx.state
    if "output_target_index" not in st:
        return ""
    indice = st.get("output_target_index")
    if indice is None:
        return TODOS_NA_TELA
    if not isinstance(indice, int) or isinstance(indice, bool):
        return ""
    lista = st.get("controllers") or []
    uniq = ""
    for posicao, c in enumerate(lista):
        if not isinstance(c, dict):
            continue
        dele = c.get("index")
        seu = dele if isinstance(dele, int) and not isinstance(dele, bool) else posicao
        if seu == indice:
            uniq = str(c.get("uniq") or "")
            break
    if not uniq:
        return ""
    for m in ctx.mesa:
        if str(m.get("uniq") or "") == uniq:
            return str(m.get("pref") or "")
    return ""


def _alvo_de_saida(ctx: Contexto) -> list[str]:
    onde = _pref_do_alvo(ctx)
    lugares = [TODOS_NA_TELA, *sorted(TODOS_OS_LUGARES)]
    return ["sim" if onde and lugar == onde else "" for lugar in lugares]


def _sem_valor() -> str:
    return str(_monta().NADA_A_DIZER)


def _frase_do_sem_driver(st: dict[str, Any]) -> str:
    with contextlib.suppress(Exception):
        perfil._com_o_src()
        from hefesto_dualsense4unix.app.actions.status_actions import (
            texto_de_controle_nao_adotado,
        )

        return texto_de_controle_nao_adotado(st) or _sem_valor()
    return _sem_valor()


def _frase_do_radio_fragil(st: dict[str, Any]) -> str:
    with contextlib.suppress(Exception):
        perfil._com_o_src()
        from hefesto_dualsense4unix.app.actions.home_actions import (
            controles_bt_frageis,
            texto_native_bt_fragil,
        )

        if not st.get("native_bt_fragil"):
            return _sem_valor()
        return texto_native_bt_fragil(controles_bt_frageis(st)) or _sem_valor()
    return _sem_valor()


_ENTRADAS: Any = None
_GABINETE: Any = None


def _entradas(recarregar: bool = False) -> Any:
    global _ENTRADAS
    if _ENTRADAS is None or recarregar:
        try:
            perfil._com_o_src()
            from hefesto_dualsense4unix.integrations.entradas_do_gabinete import (
                listar_entradas,
            )

            _ENTRADAS = tuple(listar_entradas())
        except Exception:
            return ()
    return _ENTRADAS


def _gabinete(recarregar: bool = False) -> Any:
    global _GABINETE
    if _GABINETE is None or recarregar:
        try:
            perfil._com_o_src()
            from hefesto_dualsense4unix.integrations.censo_do_gabinete import (
                ler_do_disco,
            )

            _GABINETE = ler_do_disco()
        except Exception:
            return {}
    return _GABINETE


TIQUE_LENTO_DA_08_MS = 50.0
_COLETA = [0.0]
_COMECO_DA_COLETA: dict[int, float] = {}


def _olho_da_coleta(fase: str, _info: dict[str, Any]) -> None:
    if fase == "start":
        _COMECO_DA_COLETA[threading.get_ident()] = time.perf_counter()
        return
    comeco = _COMECO_DA_COLETA.pop(threading.get_ident(), None)
    if comeco is not None:
        _COLETA[0] += time.perf_counter() - comeco


_MEDIDA_DO_TIQUE: ContextVar[Any] = ContextVar("medida_do_tique", default=None)


class _MedidaDoTique:
    PARTES = ("rádio", "exame", "mapa", "gestão")
    SUBPARTES = ("cena", "bluez", "máquina", "wifi", "mesa", "seção", "cerimônia", "acionador")

    def __init__(self) -> None:
        self.partes: dict[str, float] = {}
        self.total = self.cpu = self.coleta = 0.0
        self._marcas = (0.0, 0.0, 0.0)
        self._vez: Any = None

    def __enter__(self) -> _MedidaDoTique:
        import gc

        if _olho_da_coleta not in gc.callbacks:
            gc.callbacks.append(_olho_da_coleta)
        self._marcas = (time.perf_counter(), time.thread_time(), _COLETA[0])
        self._vez = _MEDIDA_DO_TIQUE.set(self)
        return self

    def __exit__(self, *_erro: object) -> None:
        _MEDIDA_DO_TIQUE.reset(self._vez)
        parede, cpu, coleta = self._marcas
        self.total = (time.perf_counter() - parede) * 1000
        self.cpu = (time.thread_time() - cpu) * 1000
        self.coleta = (_COLETA[0] - coleta) * 1000

    def somar(self, nome: str, desde: float) -> None:
        self.partes[nome] = self.partes.get(nome, 0.0) + (time.perf_counter() - desde) * 1000

    @contextlib.contextmanager
    def parte(self, nome: str) -> Any:
        comeco = time.perf_counter()
        try:
            yield
        finally:
            self.somar(nome, comeco)

    def linha(self) -> str:
        partes = [f"{nome} {round(self.partes.get(nome, 0.0))}" for nome in self.PARTES]
        resto = max(0.0, self.total - sum(self.partes.get(n, 0.0) for n in self.PARTES))
        dentro = [f"{nome} {round(self.partes[nome])}" for nome in self.SUBPARTES
                  if nome in self.partes]
        rotulo = [f"(rádio: {' · '.join(dentro)})"] if dentro else []
        return " · ".join([f"[08 lento] {round(self.total)} ms", f"cpu {round(self.cpu)}",
                           *partes, f"resto {round(resto)}", f"coleta {round(self.coleta)}",
                           *rotulo])

    def dizer(self) -> None:
        if self.total > TIQUE_LENTO_DA_08_MS:
            print(self.linha(), file=sys.stderr, flush=True)


@registrar("08-conexoes.html")
def pacote(ctx: Contexto) -> dict[str, Any]:
    with _MedidaDoTique() as medida:
        campos = _o_pacote(ctx, medida)
    medida.dizer()
    return campos


def _o_pacote(ctx: Contexto, medida: _MedidaDoTique) -> dict[str, Any]:
    global _ORDENS_NA_TELA, _ULTIMO_ESTADO
    st = ctx.state
    _ULTIMO_ESTADO = st if isinstance(st, dict) else {}
    _pedir_o_exame_de_entrada()
    with medida.parte("exame"):
        vivos = _itens_da_tela()
    _ORDENS_NA_TELA = tuple(getattr(i, "ordem", None) for i in vivos)

    declaracao = _declaracao()

    da_mesa = {str(m.get("uniq") or ""): m for m in ctx.mesa}

    nomes = nome_do_jogador.nomes_dos_donos()
    colunas = {}
    lidos = _lidos_das_extensoes()
    hapticas = hapticas_por_jogador(lidos)
    comeco_da_gestao = time.perf_counter()
    for c in ctx.conectados:
        uniq = str(c.get("uniq") or "")
        eu = da_mesa.get(uniq) or {}
        colunas[uniq] = {
            "via": (c.get("transport") or "").upper(),
            "bateria": _texto_da_bateria(c.get("battery_pct")),
            "nome": (selos_do_cartao(c, eu, st, declaracao, haptica=hapticas.get(int(eu.get("jogador") or 0)))
                     if eu else ""),
            "plastico": _hex_do_plastico(str(eu.get("cor") or "")),
            "desenho": colorway_do_controle(eu),
            "ponte": bool(c.get("uniq") in (st.get("pontes_confirmadas") or {})),
            "fragil": bool(c.get("uniq") in (st.get("native_bt_fragil_controles") or [])),
        }
        colunas[uniq]["numero"] = (f"P{eu['jogador']}" if eu.get("jogador")
                                   else TRAVESSAO_DA_LINHA)
        colunas[uniq]["dono"] = dono_na_linha(nomes, uniq, eu.get("jogador"), eu.get("nome"))
    medida.somar("gestão", comeco_da_gestao)
    confissao = _confissao_do_mapa()
    with medida.parte("rádio"):
        radio = campos_do_radio(ctx)
    with medida.parte("mapa"):
        mapa = _html_do_mapa()
    return {
        **campos_do_mapear(),
        "colunas": colunas,
        "blocos": {".mm-faces": mapa},
        "aparelhos": _html_dos_aparelhos(),
        **confissao,
        "dicas": _html_das_dicas(vivos, _CENA_NA_TELA),
        **_sala_na_tela(declaracao),
        "externos-lista": _html_dos_externos(ctx),
        "extensoes-lista": html_do_agora_das_extensoes(lidos),
        "mic-escopo": escopo_do_botao_do_mic(st),
        **radio, **campos_do_teste(ctx), **campos_do_diagnostico(ctx),
        "alvo-aberto": _alvo_de_saida(ctx),
        "sem-driver": _frase_do_sem_driver(st),
        "radio-fragil": _frase_do_radio_fragil(st),
        "sem_dono": {},
        "cobertura": {"pintados": 1 + 2 + 5 + len(confissao)
                      + 1 + 13 + len(CAMPOS_DO_TESTE) + len(CAMPOS_DO_DIAGNOSTICO)
                      + sum(len(v) for v in colunas.values()),
                      "sem_dono": len(SEM_DONO)},
    }


from . import fila_do_microfone, gesto  # noqa: E402
from .a02_controles import mudo as _o_mudo_da_aba_02  # noqa: E402

SEM_GESTO: dict[str, str] = {}


def _uniq(o: dict[str, Any]) -> str:
    return str(o.get("uniq") or "")


def _indice(ctx: Contexto, uniq: str) -> int | None:
    dele = ctx.por_uniq(uniq)
    i = dele.get("index")
    if isinstance(i, int) and not isinstance(i, bool):
        return i
    lista = ctx.state.get("controllers") or ctx.conectados
    for posicao, c in enumerate(lista):
        if str(c.get("uniq") or "") == uniq:
            return posicao
    return None


def _resposta(r: Any) -> tuple[bool, str]:
    if isinstance(r, tuple):
        ok, motivo = [*r, None, None][:2]
        return bool(ok), str(motivo or "")
    return bool(r), ""


def _declarar(p: Any, mesa: dict[str, Any]) -> None:
    ok, motivo = _resposta(p.machine_declare({"mesa": mesa}))
    if ok:
        return
    if not motivo:
        perfil._com_o_src()
        from hefesto_dualsense4unix.integrations.lugar_declarado import declarar_a_mesa

        if declarar_a_mesa(mesa).gravou:
            return
    raise RuntimeError(motivo or "não consegui gravar o que você declarou")


SEM_RESPOSTA_PARA_MIRAR = (
    "Não consegui falar com o serviço: o alvo pode não ter mudado. Clique de novo com o serviço "
    "de pé.")


@gesto("08-conexoes.html", "alvo")
def alvo(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    uniq = _uniq(o)
    if not uniq:
        raise ValueError("alvo: o clique não disse em qual controle")
    indice = _indice(ctx, uniq)
    if indice is None:
        raise RuntimeError(
            "Este controle não está na lista do serviço — sem ele, o alvo "
            "cairia noutro controle.")
    atual = ctx.state.get("output_target_index")
    ja_e_ele = isinstance(atual, int) and not isinstance(atual, bool) and atual == indice
    ok, motivo = _resposta(p.chamar_detalhado(
        "controller.target.set", index=None if ja_e_ele else indice))
    if not ok:
        raise RuntimeError(motivo or SEM_RESPOSTA_PARA_MIRAR)


@gesto("08-conexoes.html", "sala-altura")
def sala_altura(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    escolha = str(o.get("modo") or "")
    if escolha not in ("acima", "abaixo", ""):
        raise ValueError(f"sala-altura: {escolha!r} não é resposta desta pergunta")
    _declarar(p, {"altura_da_antena": escolha or None})


@gesto("08-conexoes.html", "sala-visada")
def sala_visada(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    escolha = str(o.get("modo") or "")
    if escolha not in ("com_gente", "livre", ""):
        raise ValueError(f"sala-visada: {escolha!r} não é resposta desta pergunta")
    _declarar(p, {"linha_de_visada": escolha or None})


def _sem_endereco() -> str:
    try:
        perfil._com_o_src()
        from hefesto_dualsense4unix.app.actions.config.secao_controles import (
            DICA_MIC_SEM_ENDERECO,
        )

        return str(DICA_MIC_SEM_ENDERECO)
    except Exception:
        return ("Este controle não tem endereço fixo, e sem ele não há onde "
                "guardar a ponte do microfone.")


def _slot(o: dict[str, Any], quantos: int, quem: str) -> int:
    bruto = str(o.get("v") or "")
    if not bruto.isdigit():
        raise ValueError(
            f"{quem}: o clique não disse em qual linha (data-v veio {bruto!r})")
    posicao = int(bruto)
    if not 0 <= posicao < quantos:
        raise RuntimeError(
            f"{quem}: esta linha está vazia — a tela tem o lugar e há "
            f"{quantos} item(ns) aqui agora")
    return posicao


def _declarar_do_externo(ctx: Contexto, o: dict[str, Any], p: Any, campo: str,
                         validos: set[str]) -> None:
    from hefesto_dualsense4unix.app.actions.external_controllers import chave_de_maquina

    nome = GESTOS_DO_EXTERNO[campo]
    uniq = str(o.get("externo") or "")
    if not uniq:
        raise ValueError(f"{nome}: o clique não disse em qual controle")
    entrada = next((e for e in (*ctx.externos, *ctx.conectados)
                    if uniq in (str(e.get("identity") or ""), str(e.get("uniq") or ""))),
                   None)
    chave = chave_de_maquina(entrada) if entrada else ""
    if not chave:
        raise RuntimeError("Este controle não está mais aqui, ou não tem endereço fixo; "
                           "sem ele a escolha não tem onde ser guardada.")
    escolha = str(o.get("valor") or "").strip()
    if escolha and escolha not in validos:
        raise ValueError(f"{nome}: {escolha!r} não é resposta desta lista")
    ok, motivo = _resposta(
        p.machine_declare({"controles": {chave: {campo: escolha or None}}}))
    if not ok:
        raise RuntimeError(motivo or "não consegui gravar o que você declarou")
    _reler_a_declaracao()


@gesto("08-conexoes.html", "externo-modo", grava="machine_declare")
def externo_modo(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    _declarar_do_externo(ctx, o, p, "modo", {v for v, _ in _MODOS_DO_EXTERNO})


@gesto("08-conexoes.html", "externo-botoes", grava="machine_declare")
def externo_botoes(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    _declarar_do_externo(ctx, o, p, "botoes", set(_FAMILIAS_DO_EXTERNO))


@gesto("08-conexoes.html", "externo-cor", grava="machine_declare")
def externo_cor(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    _declarar_do_externo(ctx, o, p, "cor", set(_nomes_de_cor_do_externo()))


GESTO_DO_APELIDO = "adaptador-renomear"


@gesto("08-conexoes.html", "vizinho-o-que-e", grava="machine_declare")
def vizinho_o_que_e(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    chave = str(o.get("alvo") or "")
    vizinhos = {v["id"] for v in _CENA_NA_TELA.get("vizinhos", ())}
    if chave not in vizinhos:
        raise ValueError(f"vizinho-o-que-e: {chave!r} não é um rádio que está na tela")
    pedido = str(o.get("valor") or "").strip()
    if not pedido:
        return {"armou": True}
    _, rotulo_do_tipo = _tipos_de_radio()
    if pedido == _a_pergunta() or pedido in _perguntas_sugeridas():
        tipo = None
    elif pedido in rotulo_do_tipo:
        tipo = None if pedido == RESPOSTA_NAO_SEI[0] else pedido
    else:
        raise ValueError(
            f"vizinho-o-que-e: {pedido!r} não é uma das respostas do produto "
            f"({sorted(rotulo_do_tipo)})")
    _declarar(p, {"radios": {chave: {"tipo": tipo}}})
    _reler_a_declaracao()
    return None


@gesto("08-conexoes.html", "aparelho-tipo", grava="machine_declare")
def aparelho_tipo(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    ap = _aparelho_na_tela(str(o.get("alvo") or ""))
    chave = _so_hex(str(ap["id"])).lower()
    if not chave:
        raise ValueError("aparelho-tipo: o aparelho não tem endereço para guardar a escolha")
    escolha = str(o.get("valor") or "").strip()
    if not escolha:
        return {"armou": True}
    if escolha not in {guarda for _, guarda, _ in TIPOS_DA_GRADE}:
        raise ValueError(
            f"aparelho-tipo: {escolha!r} não é uma das respostas da grade "
            f"({sorted(g for _, g, _ in TIPOS_DA_GRADE)})")
    declaracao = {"aparelhos": {chave: {"tipo": escolha}}}
    ok, motivo = _resposta(p.machine_declare(declaracao))
    if not ok and not motivo:
        perfil._com_o_src()
        from hefesto_dualsense4unix.integrations.lugar_declarado import declarar_a_maquina

        ok = declarar_a_maquina(declaracao).gravou
    if not ok:
        raise RuntimeError(motivo or "não consegui gravar o que você declarou")
    _reler_a_declaracao()
    return None


@gesto("08-conexoes.html", "usar-como-botoes")
def usar_como_botoes(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    global _RASCUNHO
    pedido = str(o.get("alvo") or o.get("valor") or "")
    if not pedido:
        r = _rascunho_na_tela(_CENA_NA_TELA)
        if r is None:
            raise RuntimeError(SEM_ACIONADOR)
        pedido = r.alvo
    ap = _aparelho_na_tela(pedido)
    if ap.get("tipo") != TIPO_ENTRADA:
        raise ValueError(f"usar-como-botoes: {ap.get('id')!r} não é um aparelho de entrada")
    with _TRAVA_DO_RASCUNHO:
        _RASCUNHO = _rascunho_da_linha(ap, _quem_recebe(_CENA_NA_TELA))
    return {"armou": True}


@gesto("08-conexoes.html", "acionador-nova-tecla")
def acionador_nova_tecla(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    global _RASCUNHO
    r = _o_rascunho()
    if r.esperando:
        return {"armou": True}
    evento = _evento_do_acionador(r.chave)
    if evento is None:
        raise RuntimeError("o aparelho não está ligado nesta máquina")
    from hefesto_dualsense4unix.utils.maquina import (
        AcionadorNaoAutorizadoError,
        abrir_o_aparelho_de_entrada,
        autorizar_o_acionador,
        frase_da_recusa_de_ler,
    )

    abrir = _ABRIR_O_EVENTO or (lambda e: abrir_o_aparelho_de_entrada(e, aprender=True))
    try:
        dispositivo = abrir(evento)
    except AcionadorNaoAutorizadoError:
        falta = autorizar_o_acionador(r.chave)
        if falta is not None:
            raise RuntimeError(falta) from None
        try:
            dispositivo = abrir(evento)
        except OSError as exc:
            raise RuntimeError(frase_da_recusa_de_ler(exc)) from exc
    except OSError as exc:
        raise RuntimeError(frase_da_recusa_de_ler(exc)) from exc
    with _TRAVA_DO_RASCUNHO:
        _RASCUNHO = r
        r.esperando = True
    fios.soltar("acionador-tecla", _esperar_a_tecla, r, dispositivo)
    return {"armou": True}


@gesto("08-conexoes.html", "acionador-botao")
def acionador_botao(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    global _RASCUNHO
    r = _o_rascunho()
    bruta = o.get("forma")
    forma: dict[str, Any] = bruta if isinstance(bruta, dict) else {}
    modelo = _modelo_de(_CENA_NA_TELA, str(forma.get("acionador-quem") or r.controle))
    botao = botao_da_peca(str(o.get("entrada") or ""), modelo)
    if botao is None:
        raise ValueError(f"acionador-botao: {o.get('entrada')!r} não é um botão que a troca "
                         "conhece")
    escolhida = str(forma.get("tecla") or (r.sel if r.sel is not None else ""))
    if not _CODIGO_DE_TECLA.match(escolhida):
        raise ValueError("acionador-botao: nenhuma tecla da lista está escolhida")
    with _TRAVA_DO_RASCUNHO:
        linha = next((t for t in r.teclas if t[0] == int(escolhida)), None)
        if linha is None:
            raise ValueError(f"acionador-botao: a tecla {escolhida} não está na lista")
        linha[2] = botao
        r.sel = int(escolhida)
        quem = str(forma.get("acionador-quem") or "")
        if _CHAVE_DE_CONTROLE.match(quem):
            r.controle = quem
        _RASCUNHO = r
    return None


@gesto("08-conexoes.html", "acionador-guardar", grava="machine_declare")
def acionador_guardar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    global _RASCUNHO
    r = _o_rascunho()
    bruta = o.get("forma")
    forma: dict[str, Any] = bruta if isinstance(bruta, dict) else {}
    controle = str(forma.get("acionador-quem") or r.controle)
    if not _CHAVE_DE_CONTROLE.match(controle):
        raise ValueError(f"acionador-guardar: {controle!r} não é a chave de um controle")
    if not r.chave:
        raise ValueError("acionador-guardar: o aparelho não tem a chave do kernel")
    teclas: dict[str, str | None] = {str(c): b for c, _, b in r.teclas if b}
    antes = getattr((getattr(_declaracao(), "acionadores", None) or {}).get(r.chave),
                    "teclas", None) or {}
    teclas.update({c: None for c in antes if c not in teclas})
    nome = r.nome if r.nome != ACIONADOR_SEM_NOME else None
    declaracao = {"acionadores": {r.chave: (
        {"nome": nome, "controle": controle, "teclas": teclas}
        if any(teclas.values()) else None)}}
    _declarar_o_acionador(p, declaracao)
    if declaracao["acionadores"][r.chave] is None:
        from hefesto_dualsense4unix.utils.maquina import retirar_o_acionador_autorizado

        (_RETIRAR_O_ACIONADOR or retirar_o_acionador_autorizado)(r.chave)
    with _TRAVA_DO_RASCUNHO:
        _RASCUNHO = None
    return None


def _declarar_o_acionador(p: Any, declaracao: dict[str, Any]) -> None:
    ok, motivo = _resposta(p.machine_declare(declaracao))
    if not ok and not motivo:
        perfil._com_o_src()
        from hefesto_dualsense4unix.integrations.lugar_declarado import declarar_a_maquina

        ok = declarar_a_maquina(declaracao).gravou
    if not ok:
        raise RuntimeError(motivo or "não consegui gravar o que você declarou")
    _reler_a_declaracao()


@gesto("08-conexoes.html", "receptor-descobrir")
def receptor_descobrir(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    chave = str(o.get("alvo") or "")
    if not _ha_controle_no_radio(_CENA_NA_TELA):
        raise RuntimeError(SEM_CONTROLE_NO_RADIO)
    tirado = _CENA_NA_TELA.get("descobrindo_ausente")
    receptores = {str(v["id"]) for v in [*_CENA_NA_TELA.get("vizinhos", ()),
                                         *([tirado] if tirado else [])] if _se_descobre(v)}
    wifi = (_wifi_que_se_mede(_CENA_NA_TELA)
            | ({_DESCOBERTA.chave} if _DESCOBERTA.chave in _WIFI_NO_GESTO else set()))
    if chave not in receptores | wifi:
        raise ValueError(f"receptor-descobrir: {chave!r} não é um receptor que está na tela")
    if _DESCOBERTA.chave == chave and _DESCOBERTA.ativa:
        return
    antes = _WIFI_NO_GESTO.get(chave)
    _WIFI_NO_GESTO.clear()
    if chave in wifi:
        rede = next((r for quem, r, _o in _o_wifi_da_cena(_CENA_NA_TELA) if quem == chave), None)
        _WIFI_NO_GESTO[chave] = ((str(rede.get("chave") or ""), int(rede["mhz"]))
                                 if rede is not None else antes or ("", 0))
    _DESCOBERTA.iniciar(chave, time.monotonic())


@gesto("08-conexoes.html", "receptor-cancelar")
def receptor_cancelar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    _DESCOBERTA.cancelar(time.monotonic())
    _WIFI_NO_GESTO.clear()


def _correr_o_exame_completo() -> None:
    global _EXTRAS
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations import exame_da_mesa

    declaracao = _reler_a_declaracao()
    _dispensadas_do_disco(declaracao)
    _mesa_do_radio(recarregar=True)
    _dongles(recarregar=True)
    _entradas(recarregar=True)
    _gabinete(recarregar=True)

    mesa = _mesa_declarada(declaracao)
    itens = exame_da_mesa.exame(
        altura_da_antena=mesa.get("altura_da_antena"),
        linha_de_visada=mesa.get("linha_de_visada"),
        leitura_das_ordens=_leitura_das_ordens_da_maquina(declaracao),
    )
    if not itens:
        raise RuntimeError("não consegui examinar as entradas agora")
    with contextlib.suppress(Exception):
        leitura = _conferencia_da_leitura(_ULTIMO_ESTADO)
        if leitura is not None:
            itens = [*itens, leitura]
    _EXTRAS = tuple(itens)


CHAVE_DA_LEITURA = "leitura_dos_controles"
ROTULO_DA_LEITURA = "Leitura dos controles"


def _nos_dos_controles() -> dict[str, str]:
    perfil._com_o_src()
    from hefesto_dualsense4unix.core.evdev_reader import discover_dualsense_evdevs

    return {str(chave): str(no) for chave, no in discover_dualsense_evdevs().items()}


def _abridor(porta: str) -> Callable[..., int]:
    import os

    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations import hidraw_broker_client as broker

    def abrir(caminho: str, flags: int = os.O_RDONLY) -> int:
        if porta == broker.PORTA_BROKER:
            cliente = broker.HidrawBrokerClient()
            try:
                fd = cliente.open_fd(caminho)
            finally:
                with contextlib.suppress(Exception):
                    cliente.close()
            if fd is not None:
                return fd
        return os.open(caminho, flags)

    return abrir


def _o_porque_e_a_cura_do_dono() -> tuple[str, str]:
    perfil._com_o_src()
    from hefesto_dualsense4unix.app.actions.home_actions import AVISO_DE_GRAB_PORQUE

    antes, _sep, cura = AVISO_DE_GRAB_PORQUE.rpartition("; ")
    if not antes or not cura:
        return AVISO_DE_GRAB_PORQUE, ""
    return f"{antes}.", cura[:1].upper() + cura[1:]


def _o_aviso_do_grab(
    state: dict[str, Any] | None,
) -> tuple[tuple[str, str], dict[str, Any]] | None:
    perfil._com_o_src()
    from hefesto_dualsense4unix.app.actions import home_actions

    st = state if isinstance(state, dict) else {}
    emulacao = st.get("gamepad_emulation")
    gamepad_on = bool(emulacao.get("enabled")) if isinstance(emulacao, dict) else False
    primario = next((c for c in st.get("controllers") or ()
                     if isinstance(c, dict) and c.get("connected") is True
                     and c.get("is_primary")), None)
    aviso = home_actions.aviso_de_grab(st.get("primary_grab_state"),
                                       is_primary=primario is not None,
                                       gamepad_on=gamepad_on)
    if aviso is None or primario is None:
        return None
    return aviso, primario


def _conferencia_da_leitura(state: dict[str, Any] | None, *,
                            porta: Callable[[], tuple[str, str]] | None = None,
                            grab: Callable[..., str] | None = None,
                            nos: Callable[[], dict[str, str]] | None = None) -> Any:
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations import hidraw_broker_client as broker
    from hefesto_dualsense4unix.integrations.exame_da_mesa import Item

    acende = _o_aviso_do_grab(state)
    if acende is None:
        return None
    (linha, _porque), primario = acende
    qual, motivo = (porta or broker.porta_provavel)()
    print(f"[relato] {PAGINA} · examinar-portas: {broker.linha_da_porta(qual, motivo)}",
          file=sys.stderr)
    por_endereco = {nome_do_jogador.mac(chave): str(no)
                    for chave, no in (nos or _nos_dos_controles)().items()}
    caminho = por_endereco.get(nome_do_jogador.mac(primario.get("uniq")))
    if caminho:
        estado = (grab or broker.estado_do_grab)(caminho, abrir=_abridor(qual))
        print(f"[relato] {PAGINA} · examinar-portas: {broker.linha_do_grab(caminho, estado)}"
              f" — um zero ali seria {broker.leitura_de_zero(estado)}", file=sys.stderr)
    else:
        print(f"[relato] {PAGINA} · examinar-portas: "
              f"{broker.linha_do_grab('o nó do controle principal', broker.GRAB_SEM_NO)}",
              file=sys.stderr)
    return Item(chave=CHAVE_DA_LEITURA, rotulo=ROTULO_DA_LEITURA,
                estado="atencao",
                porque=f"{linha}.", cura=_o_porque_e_a_cura_do_dono()[1] or None)


@gesto("08-conexoes.html", "ignorar", grava="machine_declare")
def ignorar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    from datetime import date

    posicao = _slot(o, len(_ORDENS_NA_TELA), "ignorar")
    ordem = _ORDENS_NA_TELA[posicao]
    if ordem is None:
        raise RuntimeError(
            "Esta linha é uma conferência, não um conselho — não há o que "
            "dispensar. Só as mudanças recomendadas se calam.")
    chave, arranjo = str(ordem.chave), str(ordem.arranjo)
    desfazendo = _ordem_calada(ordem)
    quando = "" if desfazendo else date.today().isoformat()
    guardar = "" if desfazendo else arranjo
    _declarar(p, {"ordens_dispensadas": {
        chave: {"quando": quando, "arranjo": guardar}}})
    _DISPENSADAS[chave] = guardar
    _reler_a_declaracao()


def _gravar_o_mapa(p: Any) -> None:
    ok, motivo = _resposta(p.machine_declare({"mapa": _logica_do_mapa().como_documento()}))
    if not ok:
        raise RuntimeError(motivo or "não consegui gravar o desenho do gabinete")


@gesto("08-conexoes.html", "escolher-aparelho")
def escolher_aparelho(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    caminho = str(o.get("caminho") or "").strip()
    if not caminho:
        raise ValueError(
            "O clique não disse qual aparelho — dois adaptadores iguais "
            "seriam o mesmo botão.")
    _logica_do_mapa().escolher(caminho)


@gesto("08-conexoes.html", "escolher-entrada", grava="machine_declare")
def escolher_entrada(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    numero = str(o.get("entrada") or "").strip()
    if not numero:
        raise ValueError("o clique não disse qual entrada.")
    logica = _logica_do_mapa()
    if not logica.escolhido:
        raise RuntimeError(
            "escolha antes o aparelho, na lista de cima — este gesto tem dois "
            "tempos: primeiro o que vai, depois onde vai.")
    if not logica.colocar(numero):
        raise RuntimeError(
            f"não consegui pôr o aparelho {_a_entrada_na_frase(numero, em=True)} — "
            "a entrada não está no desenho do gabinete.")
    _gravar_o_mapa(p)


@gesto("08-conexoes.html", "tirar-daqui", grava="machine_declare")
def tirar_daqui(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    numero = str(o.get("entrada") or "").strip()
    if not numero:
        raise ValueError("o clique não disse de qual entrada tirar.")
    if not _logica_do_mapa().tirar(numero):
        raise RuntimeError(f"{_a_entrada_na_frase(numero, maiuscula=True)} já está vazia.")
    _gravar_o_mapa(p)


@gesto("08-conexoes.html", "nova-entrada", grava="machine_declare")
def nova_entrada(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    face = str(o.get("face") or "").strip()
    if not face.isdigit():
        raise ValueError("o clique não disse em qual face acrescentar.")
    if not _logica_do_mapa().acrescentar_entrada(int(face)):
        raise RuntimeError("não achei essa face no desenho do gabinete.")
    _gravar_o_mapa(p)


@gesto("08-conexoes.html", "nova-extensao", grava="machine_declare")
def nova_extensao(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    numero = str(o.get("entrada") or "").strip()
    if not numero:
        raise ValueError("o clique não disse em qual entrada há a extensão.")
    if not _logica_do_mapa().acrescentar_extensao(numero):
        raise RuntimeError(
            f"não dá para pendurar uma extensão na {numero}: ou a entrada não está no "
            f"desenho, ou já é filha de outra — não há neta.")
    _gravar_o_mapa(p)


@gesto("08-conexoes.html", "novo-hub")
def novo_hub(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    if not _logica_do_mapa().perguntar_o_hub():
        raise RuntimeError(
            "não há entrada no desenho do gabinete onde ligar um hub — acrescente "
            "uma entrada a uma face antes.")


@gesto("08-conexoes.html", "novo-hub-cancelar")
def novo_hub_cancelar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    _logica_do_mapa().desistir_do_hub()


@gesto("08-conexoes.html", "novo-hub-gravar", grava="machine_declare")
def novo_hub_gravar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    from hefesto_dualsense4unix.utils.rotulo_da_entrada import MAXIMO_DO_NOME_DA_ENTRADA

    forma_lida = o.get("forma")
    forma: dict[str, Any] = forma_lida if isinstance(forma_lida, dict) else {}
    numero = str(forma.get("hub-entrada") or "").strip()
    if not numero:
        raise ValueError("a pergunta não disse em qual entrada o hub está ligado.")
    nome = str(forma.get("hub-nome") or "")
    if len(" ".join(nome.split())) > MAXIMO_DO_NOME_DA_ENTRADA:
        raise RuntimeError(
            f"O nome do hub tem até {MAXIMO_DO_NOME_DA_ENTRADA} letras.")
    if not _logica_do_mapa().acrescentar_hub(numero, nome):
        raise RuntimeError(
            f"não dá para ligar um hub {_a_entrada_na_frase(numero, em=True)}: ou a entrada não "
            f"está no desenho, ou já é filha de outra — não há neta.")
    _gravar_o_mapa(p)


@gesto("08-conexoes.html", "nova-face", grava="machine_declare")
def nova_face(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    nome = str(o.get("valor") or "").strip()
    if not nome:
        raise ValueError(
            "a face precisa de um nome — escreva no campo ao lado antes de "
            "clicar. Sem nome, não cria.")
    if not _logica_do_mapa().acrescentar_face(nome):
        raise RuntimeError("não consegui criar a face.")
    _gravar_o_mapa(p)


from collections.abc import Callable, Iterable  # noqa: E402

from hefesto_dualsense4unix.integrations import (  # noqa: E402
    censo_das_ondas,
    faixa_do_wifi,
    faixas_do_ar,
    queda_do_wifi,
    receptor_sem_fio,
)
from hefesto_dualsense4unix.integrations import (  # noqa: E402
    central_do_radio as _central_do_radio,
)
from hefesto_dualsense4unix.integrations.ar_do_adaptador import (  # noqa: E402
    CANAIS_DO_BT,
    NIVEL_ENGASGA,
    NIVEL_LISO,
    NIVEL_MEDIO,
)
from hefesto_dualsense4unix.integrations.censo_do_barramento import (  # noqa: E402
    ESPECIE_DESCONHECIDA,
    ESPECIES_SO_DE_CABO,
)
from hefesto_dualsense4unix.integrations.radio_da_mesa import (  # noqa: E402
    CAUSA_ADAPTADOR_CHEIO,
    CAUSA_INTERFERENCIA,
    CAUSA_LONGE,
    CAUSA_LONGE_PAUSADA,
    CAUSA_SEM_SINAL,
    HZ_DA_PONTE,
    PONTES_POR_ADAPTADOR_MEDIDO,
    QUEDA_PASSOU_DO_PRAZO,
    SEGURA_O_NIVEL_S,
    ControleNoAr,
    Diagnostico,
    OrcamentoDoAdaptador,
    quantos_com_som,
    ar_da_porta,
    atualizar_a_referencia,
    cabe_no_adaptador,
    custo_da_ponte,
    diagnosticar_o_movimento,
    n_max_do_adaptador,
    nivel_do_movimento,
)

PONTES_POR_ADAPTADOR = PONTES_POR_ADAPTADOR_MEDIDO
MARGINAL_DA_PONTE = custo_da_ponte()
OPCAO_DA_FALTA = ""
FALAS_DA_FALTA = {
    "a": ("Falta {n} adaptador", "Faltam {n} adaptadores", "Cabe em {lugar}"),
    "b": ("Pede mais {n} adaptador", "Pede mais {n} adaptadores", "Melhor em {lugar}"),
    "c": ("+{n} adaptador", "+{n} adaptadores", "Som em {lugar}"),
}
FALA_DA_PORTA = "Use porta direta"
FALA_DO_PRAZO = "Som não subiu"
DICA_DA_FALTA = ("Som e vibração pelo Bluetooth pedem {pedidos} nesta formação: em porta direta, "
                 "sem hub e longe de USB 3.0. Até lá, a vibração vai pelos motores.")
DICA_DO_ASSENTO = ("Mudar de adaptador é esquecer e parear de novo, com PS + Create, entre "
                   "uma partida e outra.")
DICA_DO_PRAZO = "A vibração vai pelos motores até o som subir."
DICA_DO_MOVIMENTO = {
    NIVEL_LISO: "Movimento por segundo: completo",
    NIVEL_MEDIO: "Movimento por segundo: reduzido",
    NIVEL_ENGASGA: "Movimento por segundo: engasga",
    "": "Movimento por segundo",
}
FRASE_DA_CAUSA = {
    CAUSA_LONGE: "Movimento por segundo: longe do adaptador",
    CAUSA_LONGE_PAUSADA: ("Movimento por segundo: longe do adaptador, som e vibração "
                          "pausados para não perder botão"),
    CAUSA_INTERFERENCIA: "Movimento por segundo: interferência no adaptador",
    CAUSA_ADAPTADOR_CHEIO: "Movimento por segundo: adaptador cheio",
    CAUSA_SEM_SINAL: "Movimento por segundo: sinal desconhecido",
}


def dica_do_movimento(nivel: str, causa: str = "") -> str:
    return FRASE_DA_CAUSA.get(causa) or DICA_DO_MOVIMENTO[nivel]


SEGURE = "Segure PS + Create"
NOMEAR = "Nomear"
ADAPTADOR_SEM_NOME = "Adaptador"
MARCA_VARRENDO = ("Outro programa está procurando aparelhos por aqui. "
                  "Controle novo vai para outro adaptador.")
USB3_AO_LADO = "Entrada USB 3.0: faz ruído no rádio. Prefira uma 2.0."
PROCURAR_LIGADO = "LIGADO"
PROCURAR_DESLIGADO = "DESLIGADO"
TRAVESSAO_DO_PROCURAR = "—"
PROCURAR_RECUSA = "o rádio não ligou nem desligou a busca agora"
TRACO_CURTO = "\u2013"

NAO_CONECTOU = "Não conectou"
PAREAR = "Parear"
TIRAR_A_LINHA = "Tirar esta linha"
ESPERANDO_CHEGAR = "esperando um controle chegar"
DESLIGADO = "Desligado"
CONECTADO = "Conectado"
USB = "USB"
ESQUECER = "Esquecer"
ESPERA_NA_TELA_S = _central_do_radio.PRAZO_DO_PENDENTE_S
LEMBRA_O_NAO_CONECTOU_S = _central_do_radio.LEMBRA_O_NAO_CONECTOU_S

TIPO_ACESSORIO = _dados_do_mapa.TIPO_DO_ACESSORIO
CATEGORIA_ACESSORIO = {"glifo": "acessorio", "palavra": "acessório", "legenda": "Acessório",
                       "cor": f"var(--sala-{TIPO_ACESSORIO})",
                       "cor_na_regua": f"var(--c-{TIPO_ACESSORIO})"}

GLIFO_DO_TIPO = {
    "teclado": "teclado", "mouse": "mouse", "caixa": "caixa", "caixa_de_som": "caixa",
    "fone": "fone", "webcam": "webcam", "wifi": "wifi", "celular": "celular",
    "relogio": "relogio", TIPO_ACESSORIO: CATEGORIA_ACESSORIO["glifo"],
    "gamepad": "ds", "entrada": "botoes", "controle": "ds", "volante": "volante",
    "microfone": "mic", "receptor": "receptor", "balanca": "balanca", "pulseira": "pulseira",
    "pessoal": "pessoal", "outro": "cubo",
}
GLIFO_DO_NAO_SEI = "ajuda"


def glifo_do_tipo(tipo: object) -> str:
    return GLIFO_DO_TIPO.get(str(tipo or ""), GLIFO_DO_NAO_SEI)


PALAVRA_DO_TIPO = {"teclado": "teclado", "mouse": "mouse", "fone": "fone",
                   "caixa": "caixa de som", "webcam": "webcam", "outro": "aparelho",
                   "celular": "celular", "relogio": "relógio",
                   TIPO_ACESSORIO: CATEGORIA_ACESSORIO["palavra"], "gamepad": "controle",
                   "entrada": "aparelho de entrada"}


def nome_do_tipo(tipo: str) -> str:
    if tipo == "outro":
        return dict(TIPOS_DE_RADIO)[tipo]
    return PALAVRA_DO_TIPO.get(tipo, "aparelho").capitalize()

TIPOS_DA_GRADE: tuple[tuple[str, str, str], ...] = (
    ("Controle", "controle", "ds"), ("Fone", "fone", "fone"), ("Caixa de som", "caixa", "caixa"),
    ("Teclado", "teclado", "teclado"), ("Mouse", "mouse", "mouse"),
    ("Celular", "celular", "celular"), ("Relógio", "relogio", "relogio"),
    ("Acessório", TIPO_ACESSORIO, "acessorio"), ("Outro", "outro", "ajuda"),
)
TIPO_DA_LINHA_PELA_ESCOLHA = {"controle": "gamepad"}
TIPOS_QUE_SAO_RECEPTOR = frozenset({"teclado", "mouse", "receptor"})
SEM_TIPO = "Sem tipo"
SEM_TIPO_DICA = "O Bluetooth não disse o que ele é"
SEM_NOME = "Aparelho sem nome"


def html_da_grade_de_tipos() -> str:
    opcoes = "".join(
        f'<button class="tipo-op" data-gesto="aparelho-tipo" data-alvo="" value="{_x(guarda)}">'
        f'{_ic(glifo, "ds" if glifo == "ds" else "")}<span>{_x(rotulo)}</span></button>'
        for rotulo, guarda, glifo in TIPOS_DA_GRADE)
    return (
        '<div class="tela-nova" id="tipo-do-aparelho">'
        '<div class="tn-cx tipo-cx" role="dialog" aria-modal="true" '
        'aria-label="O que é este aparelho">'
        '<div class="tn-topo"><span class="tn-tit">O que é este aparelho?</span>'
        '<a class="tn-x" href="#" data-dica="Fechar">\u00d7</a></div>'
        f'<div class="tn-corpo"><div class="tipo-grade">{opcoes}</div></div>'
        '</div></div>')

TIPO_ENTRADA = "entrada"
SO_OCUPA_A_PORTA = frozenset({"webcam", TIPO_ENTRADA})
USAR_COMO_BOTOES = "Pedal e botões USB"
DICA_DO_USAR_COMO = "As teclas de um teclado, pedal ou botão USB viram botões de um controle"
ACIONADOR_SEM_NOME = "Acionador USB"
TITULO_DO_ACIONADOR = "{nome} · usar como botões de"
DICA_DO_ACIONADOR = "Aperte uma tecla do acionador e clique no botão do controle em que a tecla cai"
ESPERAR_A_TECLA = "Esperar a próxima tecla"
ROTULO_DA_TECLA = "Tecla {n}"
ESPERA_DA_TECLA_S = 10.0
_BRILHO_DO_DESTINO = "{{filter:drop-shadow(0 0 1.2px var(--purple)) drop-shadow(0 0 2.4px var(--purple))}}"
PECAS_SO_DE_ALVO = frozenset({"ps"})


def onde_a_peca_acende(raiz: str, prefixo: str, peca: str) -> list[str]:
    seletores = [f"{raiz} #{prefixo}{peca}"]
    if peca in PECAS_SO_DE_ALVO:
        seletores.append(f"{raiz} #{prefixo}glifo-{peca}")
    return seletores


_CODIGO_DE_TECLA = re.compile(r"^[0-9]{1,3}$")
_CHAVE_DE_CONTROLE = re.compile(r"^[0-9a-f]{12}$")


def _botoes_do_desenho() -> tuple[tuple[str, str, str], ...]:
    from hefesto_dualsense4unix.core.remapeamento_de_botao import REMAPEAVEIS

    from . import a13_mapa_do_controle as a13

    vistos: dict[str, tuple[str, str, str]] = {}
    for b in a13.BOTOES_DA_PAGINA:
        if b.motor in REMAPEAVEIS and b.peca not in vistos:
            vistos[b.peca] = (b.peca, b.motor, b.nome.removesuffix(" clique"))
    return tuple(vistos.values())


MODELO_DUALSENSE = "dualsense"
PREFIXO_DA_PECA = {MODELO_DUALSENSE: "ac-", "pro": "ac-pro-", "8bitdo": "ac-8bitdo-"}
_DIRECOES_DO_DPAD = {"dpad_up": "ABS_HAT0Y-", "dpad_down": "ABS_HAT0Y+",
                     "dpad_left": "ABS_HAT0X-", "dpad_right": "ABS_HAT0X+"}
_ENTRADAS_DOS_EXTERNOS = {
    "BTN_SOUTH": ("b", "B"), "BTN_EAST": ("a", "A"), "BTN_NORTH": ("x", "X"),
    "BTN_WEST": ("y", "Y"), "BTN_TL": ("l", "L"), "BTN_TR": ("r", "R"),
    "BTN_TL2": ("zl", "ZL"), "BTN_TR2": ("zr", "ZR"), "BTN_THUMBL": ("stick_l", "L3"),
    "BTN_THUMBR": ("stick_r", "R3")}
ENTRADAS_DO_MODELO: dict[str, dict[str, tuple[str, str]]] = {
    "pro": {**_ENTRADAS_DOS_EXTERNOS,
            "BTN_SELECT": ("minus", "Menos"), "BTN_START": ("plus", "Mais"),
            **{evdev: (botao, _nomes_dos_botoes.nome(botao)) for evdev, botao in (
                ("ABS_HAT0Y-", "dpad_up"), ("ABS_HAT0Y+", "dpad_down"),
                ("ABS_HAT0X-", "dpad_left"), ("ABS_HAT0X+", "dpad_right"))}},
    "8bitdo": {**_ENTRADAS_DOS_EXTERNOS,
               "BTN_SELECT": ("select", "Select"), "BTN_START": ("start", "Start")},
}
O_DPAD_INTEIRO = {"8bitdo": "dpad"}
MARCADA_DO_MODELO: dict[str, tuple[tuple[str, str], ...]] = {
    "pro": ((".peca", "fill:var(--purple)"), (".regiao", "fill:var(--purple);opacity:.55")),
    "8bitdo": ((".peca", "stroke:var(--purple)"),),
}
_MODELO_DO_SIMBOLO = {"ext-pro": "pro", "ext-8bitdo": "8bitdo"}


def _evdev_do_botao(botao: str) -> str | None:
    from hefesto_dualsense4unix.core.evdev_reader import BOTOES_DO_LEITOR

    if botao in _DIRECOES_DO_DPAD:
        return _DIRECOES_DO_DPAD[botao]
    lido = {"l2": "l2_btn", "r2": "r2_btn"}.get(botao, botao)
    return next((codigo for codigo, nome in BOTOES_DO_LEITOR.items() if nome == lido), None)


def peca_do_botao(botao: str, modelo: str = MODELO_DUALSENSE) -> str:
    tabela = ENTRADAS_DO_MODELO.get(modelo)
    if tabela is None:
        return next((peca for peca, motor, _ in _botoes_do_desenho() if motor == botao), botao)
    achada = tabela.get(_evdev_do_botao(botao) or "")
    if achada is not None:
        return achada[0]
    return O_DPAD_INTEIRO.get(modelo, botao) if botao in _DIRECOES_DO_DPAD else botao


def botao_da_peca(peca: str, modelo: str = MODELO_DUALSENSE) -> str | None:
    tabela = ENTRADAS_DO_MODELO.get(modelo)
    if tabela is None:
        return next((motor for p, motor, _ in _botoes_do_desenho() if p == peca), None)
    evdev = next((ev for ev, (entrada, _) in tabela.items() if entrada == peca), None)
    return next((motor for _, motor, _ in _botoes_do_desenho()
                 if evdev is not None and _evdev_do_botao(motor) == evdev), None)


def nome_do_botao(botao: str | None, modelo: str = MODELO_DUALSENSE) -> str:
    tabela = ENTRADAS_DO_MODELO.get(modelo)
    achada = tabela.get(_evdev_do_botao(botao or "") or "") if tabela else None
    if achada is not None:
        return achada[1]
    return next((nome for _, motor, nome in _botoes_do_desenho() if motor == botao),
                TRACO_CURTO)


def _modelo_de(cena: dict[str, Any], chave: str) -> str:
    modelo = (cena.get("modelo_de") or {}).get(chave)
    return modelo if modelo in ENTRADAS_DO_MODELO else MODELO_DUALSENSE


@_dataclasses.dataclass
class _Rascunho:
    alvo: str
    chave: str
    nome: str
    controle: str
    teclas: list[list[Any]] = _dataclasses.field(default_factory=list)
    sel: int | None = None
    esperando: bool = False


_RASCUNHO: _Rascunho | None = None
_TRAVA_DO_RASCUNHO = threading.Lock()


def _rascunho_da_linha(ap: dict[str, Any], quem: list[tuple[str, str]]) -> _Rascunho:
    teclas = [[int(c), str(r), b] for c, r, b in ap.get("teclas") or ()]
    controle = str(ap.get("controle") or "") or (quem[0][0] if quem else "")
    return _Rascunho(alvo=str(ap["id"]), chave=str(ap.get("chave") or ""),
                     nome=str(ap.get("nome") or ap.get("rotulo") or ACIONADOR_SEM_NOME),
                     controle=controle, teclas=teclas,
                     sel=teclas[0][0] if teclas else None)


def _acionadores_da_cena(cena: dict[str, Any]) -> list[dict[str, Any]]:
    return [a for a in cena.get("aparelhos", ()) if a.get("tipo") == TIPO_ENTRADA]


def _rascunho_na_tela(cena: dict[str, Any]) -> _Rascunho | None:
    linhas = _acionadores_da_cena(cena)
    r = _RASCUNHO
    if r is not None and any(str(a["id"]) == r.alvo for a in linhas):
        return r
    return _rascunho_da_linha(linhas[0], _quem_recebe(cena)) if linhas else None


def _quem_recebe(cena: dict[str, Any]) -> list[tuple[str, str]]:
    return [(str(k), str(n)) for k, n in cena.get("quem_recebe") or ()]


SUFIXO_DO_NOME = ((MODELO_DUALSENSE, "ds"), ("pro", "pro"), ("8bitdo", "8bitdo"))


def _os_nomes_do_botao(botao: str | None) -> str:
    return "".join(f'<span class="ac-n ac-n-{sufixo}">{_x(nome_do_botao(botao, modelo))}</span>'
                   for modelo, sufixo in SUFIXO_DO_NOME)


def html_das_teclas(r: _Rascunho | None) -> str:
    if r is None:
        return ""
    return "".join(
        '<label class="ac-tecla">'
        f'<input type="radio" name="ac-t" value="{codigo}" data-linha="tecla"'
        f'{" checked" if codigo == r.sel else ""}>'
        f'<span class="ac-de">{_x(rotulo)}</span><span class="ac-seta">→</span>'
        f'<span class="ac-para">{_os_nomes_do_botao(botao)}</span></label>'
        for codigo, rotulo, botao in r.teclas)


def html_de_quem_recebe(r: _Rascunho | None, quem: list[tuple[str, str]],
                        modelos: dict[str, str] | None = None) -> str:
    escolhido = r.controle if r is not None else ""
    opcoes = []
    for chave, nome in quem:
        modelo = (modelos or {}).get(chave)
        do_modelo = f' data-modelo="{modelo}"' if modelo else ""
        marca = " selected" if chave == escolhido else ""
        opcoes.append(f'<option value="{_x(chave)}"{do_modelo}{marca}>{_x(nome)}</option>')
    return "".join(opcoes)


def css_do_brilho(r: _Rascunho | None, modelos: tuple[str, ...] = (MODELO_DUALSENSE,)) -> str:
    regras = []
    for modelo in modelos:
        pecas = [] if r is None else list(dict.fromkeys(
            peca_do_botao(str(b), modelo) for _, _, b in r.teclas if b))
        if pecas and modelo == MODELO_DUALSENSE:
            regras.append(pintura_dos_vistos("#acionador", PREFIXO_DA_PECA[modelo], pecas))
        elif pecas:
            regras.extend(",".join(f"#acionador #{PREFIXO_DA_PECA[modelo]}{p}>{filho}"
                                   for p in pecas) + "{" + cor + "}"
                          for filho, cor in MARCADA_DO_MODELO.get(modelo, ()))
    return "".join(regras)


def campos_do_acionador(cena: dict[str, Any]) -> dict[str, Any]:
    r = _rascunho_na_tela(cena)
    return {
        "acionador-titulo": TITULO_DO_ACIONADOR.format(
            nome=r.nome if r is not None else ACIONADOR_SEM_NOME),
        "acionador-quem": html_de_quem_recebe(r, _quem_recebe(cena), cena.get("modelo_de")),
        "acionador-teclas": html_das_teclas(r),
        "acionador-brilho": css_do_brilho(r),
        "acionador-brilho-de-fora": css_do_brilho(r, tuple(ENTRADAS_DO_MODELO)),
        "acionador-desenho": (cena.get("colorway_de") or {}).get(r.controle, "") if r else "",
        "acionador-qual": opcoes_de_acionador(cena, r),
        "acionador-nenhum": "" if r is not None else "sim",
    }


SEM_ACIONADOR = "Nenhum teclado, pedal ou botão USB ligado"
DICA_SEM_ACIONADOR = f"{SEM_ACIONADOR}: ligue um para usar as teclas como botões"


def opcoes_de_acionador(cena: dict[str, Any], r: _Rascunho | None) -> str:
    linhas = _acionadores_da_cena(cena)
    if len(linhas) < 2:
        return ""
    return "".join(
        f'<option value="{_x(a["id"])}"{" selected" if r and str(a["id"]) == r.alvo else ""}>'
        f'{_x(nome_na_conexoes(a) or ACIONADOR_SEM_NOME)}</option>' for a in linhas)


def botao_do_usar_como(cena: dict[str, Any]) -> str:
    nenhum = not _acionadores_da_cena(cena)
    return (f'<a class="btn usar-como{" apagado" if nenhum else ""}" href="#acionador" '
            f'aria-disabled="{str(nenhum).lower()}" data-gesto="usar-como-botoes" '
            'data-campo="acionador-nenhum" data-hef-alvo="classe" data-hef-classe="apagado" '
            f'data-hef-atributo="aria-disabled" data-dica-aceso="{DICA_DO_USAR_COMO}" '
            f'data-dica-apagado="{DICA_SEM_ACIONADOR}" '
            f'data-dica="{DICA_SEM_ACIONADOR if nenhum else DICA_DO_USAR_COMO}">'
            f'{_ic("botoes")} {USAR_COMO_BOTOES}</a>')


def html_do_acionador(cena: dict[str, Any], desenho: str) -> str:
    c = campos_do_acionador(cena)
    alvo = _x(next((str(a["id"]) for a in _acionadores_da_cena(cena)), ""))
    return (
        '<div class="tela-nova" id="acionador">'
        '<div class="tn-cx ac-cx" role="dialog" aria-modal="true" '
        'aria-label="Usar o acionador como botões">'
        f'<div class="tn-topo"><span class="tn-tit" data-campo="acionador-titulo">'
        f'{_x(c["acionador-titulo"])}</span>'
        '<select class="ac-qual" aria-label="Qual aparelho" data-gesto="usar-como-botoes" '
        f'data-campo="acionador-qual" data-hef-alvo="html">{c["acionador-qual"]}</select>'
        '<select class="ac-quem" aria-label="De qual controle" data-campo="acionador-quem" '
        f'data-hef-alvo="html">{c["acionador-quem"]}</select>'
        '<a class="tn-x" href="#" data-dica="Fechar">\u00d7</a></div>'
        '<div class="tn-corpo ac-corpo">'
        f'<div class="ac-lista"><div class="ac-dica">{DICA_DO_ACIONADOR}</div>'
        '<div class="ac-teclas" data-campo="acionador-teclas" data-hef-alvo="html">'
        f'{c["acionador-teclas"]}</div>'
        f'<button class="btn ac-mais" data-gesto="acionador-nova-tecla" data-alvo="{alvo}">'
        f'{ESPERAR_A_TECLA}</button></div>'
        f'<div class="ac-desenho">{desenho}</div></div>'
        '<div class="tn-rod"><a class="btn" href="#">Cancelar</a>'
        f'<a class="btn roxo" href="#" data-gesto="acionador-guardar" data-hef-forma="acionador" '
        f'data-alvo="{alvo}">Guardar</a></div>'
        '<style data-campo="acionador-brilho" data-hef-alvo="html">'
        f'{c["acionador-brilho"]}</style>'
        '<style data-campo="acionador-brilho-de-fora" data-hef-alvo="html">'
        f'{c["acionador-brilho-de-fora"]}</style>'
        '</div></div>')


def _os_acionadores_declarados(declaracao: Any, lugares: list[dict[str, Any]]
                               ) -> list[dict[str, Any]]:
    declarados = getattr(declaracao, "acionadores", None)
    if not lugares or not isinstance(declarados, dict):
        return []
    linhas = []
    for chave, a in declarados.items():
        teclas = getattr(a, "teclas", None) or {}
        linhas.append({
            "id": chave, "chave": chave, "tipo": TIPO_ENTRADA, "lugar": lugares[0]["id"],
            "nome": str(getattr(a, "nome", None) or ""), "rotulo": ACIONADOR_SEM_NOME,
            "controle": str(getattr(a, "controle", None) or ""), "fixo": True,
            "esperando": False,
            "teclas": [(int(c), ROTULO_DA_TECLA.format(n=n), b)
                       for n, (c, b) in enumerate(teclas.items(), 1)]})
    return linhas


def _os_acionadores_nao_declarados(declaracao: Any, lugares: list[dict[str, Any]]
                                   ) -> list[dict[str, Any]]:
    declarados = getattr(declaracao, "acionadores", None)
    if not lugares:
        return []
    possiveis = em_fundo.em_fundo("acionadores", _ler_os_acionadores_possiveis, ACIONADORES_S)
    return [{"id": a.chave, "chave": a.chave, "tipo": TIPO_ENTRADA, "lugar": lugares[0]["id"],
             "nome": a.nome, "rotulo": ACIONADOR_SEM_NOME, "controle": "", "fixo": True,
             "esperando": False, "teclas": []}
            for a in possiveis or ()
            if not isinstance(declarados, dict) or a.chave not in declarados]


def _os_acionadores(declaracao: Any, lugares: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return (_os_acionadores_declarados(declaracao, lugares)
            + _os_acionadores_nao_declarados(declaracao, lugares))


def _quem_recebe_da_mesa(ctx: Contexto, declaracao: Any) -> list[tuple[str, str]]:
    quem: list[tuple[str, str]] = []
    for m in ctx.mesa:
        chave = _so_hex(str(m.get("uniq") or "")).lower()
        if _CHAVE_DE_CONTROLE.match(chave) and all(k != chave for k, _ in quem):
            quem.append((chave, _nome_de_quem_recebe(m)))
    for chave, entrada in _os_externos_que_recebem(ctx):
        if all(k != chave for k, _ in quem):
            quem.append((chave, _nome_do_externo_que_recebe(entrada)))
    for a in (getattr(declaracao, "acionadores", None) or {}).values():
        chave = str(getattr(a, "controle", None) or "")
        if chave and all(k != chave for k, _ in quem):
            quem.append((chave, nome_do_jogador.como_se_chama(chave, _cor_declarada_de(chave))))
    return quem


def _os_externos_que_recebem(ctx: Contexto) -> list[tuple[str, dict[str, Any]]]:
    from hefesto_dualsense4unix.app.actions.home_actions import externos_na_mesa

    return [(chave, e) for e in externos_na_mesa(None, getattr(ctx, "externos", None) or ())
            if _marcas.ganha_controle_virtual(e) and (chave := _marcas.chave_de_maquina(e))]


def _nome_do_externo_que_recebe(entrada: dict[str, Any]) -> str:
    return _maiuscula(_marcas.friendly_type(entrada).partition(" (")[0])


def _modelos_da_mesa(ctx: Contexto) -> dict[str, str]:
    return {chave: _MODELO_DO_SIMBOLO[simbolo]
            for chave, e in _os_externos_que_recebem(ctx)
            if (simbolo := simbolo_do_externo(e)) in _MODELO_DO_SIMBOLO}


def _nome_de_quem_recebe(m: dict[str, Any]) -> str:
    dado = nome_do_jogador.o_nome_de(nome_do_jogador.nomes_dos_donos(), m.get("uniq"))
    nome, via = dado or nome_sem_dono(m.get("nome")), str(m.get("via") or "")
    return nome if dado or m.get("cor") or not via else f"{nome} · {via}"


def _colorways_da_mesa(ctx: Contexto) -> dict[str, str]:
    return {_so_hex(str(m.get("uniq") or "")).lower(): colorway_do_controle(m) for m in ctx.mesa}


_RAIZ_DAS_ENTRADAS: Any = None
ACIONADORES_S = 2.0


def _ler_os_acionadores_possiveis() -> list[Any]:
    from hefesto_dualsense4unix.utils.maquina import acionadores_possiveis

    return acionadores_possiveis(_RAIZ_DAS_ENTRADAS)


_ABRIR_O_EVENTO: Callable[[str], Any] | None = None
_RETIRAR_O_ACIONADOR: Callable[[str], None] | None = None


def _evento_do_acionador(chave: str) -> str | None:
    from hefesto_dualsense4unix.utils.maquina import aparelhos_de_entrada

    return next((a.evento for a in aparelhos_de_entrada(_RAIZ_DAS_ENTRADAS) if a.chave == chave),
                None)


def _esperar_a_tecla(r: _Rascunho, dispositivo: Any, prazo_s: float = ESPERA_DA_TECLA_S
                     ) -> None:
    try:
        fim = time.monotonic() + prazo_s
        while (restante := fim - time.monotonic()) > 0:
            if not prontos_para_ler([dispositivo.fd], restante):
                return
            ev = dispositivo.read_one()
            if ev is None:
                continue
            if getattr(ev, "type", None) == 1 and getattr(ev, "value", None) == 1:
                codigo = int(ev.code)
                with _TRAVA_DO_RASCUNHO:
                    if all(t[0] != codigo for t in r.teclas):
                        r.teclas.append([codigo, ROTULO_DA_TECLA.format(n=len(r.teclas) + 1),
                                         None])
                    r.sel = codigo
                return
    except Exception as exc:
        print(f"[08] a espera da tecla do acionador caiu: {exc}", file=sys.stderr, flush=True)
    finally:
        r.esperando = False
        with contextlib.suppress(OSError):
            dispositivo.close()


def _o_rascunho() -> _Rascunho:
    r = _rascunho_na_tela(_CENA_NA_TELA)
    if r is None:
        raise ValueError("acionador: nenhum aparelho de entrada está na tela")
    return r


BOTOES_DE_PAREAR = {PID_DUALSENSE_TEXTO: "PS + Create", PID_DUALSENSE_EDGE_TEXTO: "PS + Create",
                    **dict.fromkeys(sorted(PIDS_DUALSHOCK_4_TEXTO), "PS + Share")}
ICONE_DO_CUSTO = {"mic": "mic", "som": "som", "haptica": "vibra"}
COR_DO_TIPO = {
    tipo: f"var(--sala-{tipo})"
    for tipo in ("teclado", "mouse", "webcam", "caixa", "fone", "outro", "celular", "relogio",
                 "gamepad")
}
COR_DO_TIPO[TIPO_ACESSORIO] = CATEGORIA_ACESSORIO["cor"]
COR_EMPRESTADA = {"entrada": "webcam"}
ARTIGO_DO_TIPO = {"caixa": "a", "webcam": "a"}
COLUNAS_DA_LINHA = (("entrada", "Entrada", "botoes"), ("giro", "Giroscópio", "giro"),
                    ("mic", "Mic", "mic"), ("som", "Som", "som"), ("vibra", "Vibração", "vibra"))
CAMPO_DA_COLUNA = {"entrada": "hz-movimento", "giro": "hz-giro", "mic": "hz-voz",
                   "som": "hz-som", "vibra": "hz-vibra"}
COLUNAS_DO_TIPO = {"teclado": ("entrada",), "mouse": ("entrada",), "gamepad": ("entrada",),
                   "fone": ("mic", "som"), "caixa": ("som",), "caixa_de_som": ("som",)}
PASSAGEIROS = (("giro", "Giroscópio e acelerômetro"), ("touch", "Touchpad"),
               ("botoes", "Botões, sticks e gatilhos"))


def _x(texto: object) -> str:
    return html.escape("" if texto is None else str(texto), quote=True)


def _ic(nome: str, classe: str = "") -> str:
    extra = f" {classe}" if classe else ""
    return f'<svg class="i{extra}" aria-hidden="true"><use href="#rd-{nome}"/></svg>'


PEDINDO_PARA_PAREAR = "Pedindo para parear"


def icone_da_dica(nome: str) -> str:
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations.dicas_da_conexao import ICONE_PULSO

    if nome == ICONE_PULSO:
        return '<span class="cd-pulso" aria-hidden="true"></span>'
    return _ic(nome)


def _silhueta(ap: dict[str, Any], classe: str = "ds") -> str:
    cor = ap.get("cor") or "var(--texto-mudo)"
    return (f'<svg class="i {classe}" aria-hidden="true" style="color:{_x(cor)}">'
            f'<use href="#rd-ds"/></svg>')


def _maiuscula(frase: str) -> str:
    return frase[:1].upper() + frase[1:]


def _cor_de(ap: dict[str, Any]) -> str:
    tipo = str(ap.get("tipo"))
    return str(ap.get("cor")
               or COR_DO_TIPO.get(COR_EMPRESTADA.get(tipo, tipo), "var(--texto-mudo)"))


def _hz(valor: Any) -> str:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        return ""
    return f"{round(valor)} Hz"


def nome_na_conexoes(ap: dict[str, Any]) -> str:
    nome = str(ap.get("nome") or "")
    if ap.get("tipo") != "controle":
        return nome or str(ap.get("rotulo") or "")
    return nome or nome_sem_dono(ap.get("cor_nome"))


def como_se_chama(ap: dict[str, Any]) -> str:
    if ap.get("tipo") == "controle":
        return f"<b>{_x(nome_na_conexoes(ap))}</b>"
    nome = str(ap.get("nome") or "")
    artigo = ARTIGO_DO_TIPO.get(str(ap.get("tipo")), "o")
    return f"{artigo} <b>{_x(nome or ap.get('rotulo') or '')}</b>"


def _produto_do_modalias(modalias: object) -> str:
    m = re.search("v" + VID_SONY_TEXTO.upper() + r"p([0-9A-F]{4})", str(modalias or ""), re.I)
    return m.group(1).lower() if m else ""


def gesto_de_parear(ap: dict[str, Any]) -> str:
    if ap.get("tipo") != "controle":
        return ""
    modelo = _produto_do_modalias(ap.get("modalias"))
    if not modelo and not ap.get("modalias"):
        return SEGURE
    botoes = BOTOES_DE_PAREAR.get(modelo, "")
    return f"Segure {botoes}" if botoes else ""


def _desenho_de(ap: dict[str, Any], classe: str = "ds") -> str:
    if ap.get("tipo") == "controle":
        return _silhueta(ap, classe)
    return (f'<svg class="i ico" aria-hidden="true" style="color:{_x(_cor_de(ap))}">'
            f'<use href="#rd-{glifo_do_tipo(ap.get("tipo"))}"/></svg>')


DENTRO_DA_MAQUINA = "Dentro da máquina"


def como_se_chama_o_lugar(lug: dict[str, Any]) -> str:
    if lug.get("nome"):
        return f"o <b>{_x(lug['nome'])}</b>"
    entrada = str(lug.get("entrada") or "")
    if entrada == DENTRO_DA_MAQUINA:
        return f"o adaptador <b>{_x(entrada[0].lower() + entrada[1:])}</b>"
    return f"a <b>{_x(entrada)}</b>"


def _titulo_do_lugar(lug: dict[str, Any]) -> str:
    return str(lug.get("nome") or lug.get("entrada") or "")


def _moradores(cena: dict[str, Any], lid: str) -> list[dict[str, Any]]:
    return [a for a in cena.get("aparelhos", ()) if a.get("lugar") == lid]


def _no_ar(ap: dict[str, Any]) -> bool:
    return not ap.get("nao_conectou") and not ap.get("desligado")


TIPOS_QUE_DIVIDEM_O_AR = ("controle", "gamepad")


def _controles_no_radio(cena: dict[str, Any], lid: str) -> list[dict[str, Any]]:
    return [a for a in _moradores(cena, lid)
            if a.get("tipo") in TIPOS_QUE_DIVIDEM_O_AR and _no_ar(a)
            and not a.get("usb") and not a.get("esperando")]


SEM_CONTROLE_NO_RADIO = "A faixa só se mede com um controle ligado sem fio."


def _ha_controle_no_radio(cena: dict[str, Any]) -> bool:
    return any(_controles_no_radio(cena, str(lug["id"])) for lug in cena.get("lugares") or ())


def _ar_do_lugar(cena: dict[str, Any], lid: str) -> float:
    lug: dict[str, Any] = next((g for g in cena.get("lugares", ()) if str(g.get("id")) == lid), {})
    return ar_da_porta(bool(lug.get("hub")))


def n_max_do_lugar(cena: dict[str, Any], lid: str) -> int:
    publicado = _dicionario(cena.get("teto_publicado")).get(lid)
    if isinstance(publicado, int) and not isinstance(publicado, bool):
        return publicado
    return n_max_do_adaptador(
        len(_controles_no_radio(cena, lid)), ar=_ar_do_lugar(cena, lid),
        teto=PONTES_POR_ADAPTADOR)


def _a_conta_fecha(cena: dict[str, Any], lid: str) -> bool:
    return cabe_no_adaptador(
        _ar_do_lugar(cena, lid), controles=len(_controles_no_radio(cena, lid)),
        pontes=len(_pontes(cena, lid)), teto=n_max_do_lugar(cena, lid))


DONO_USB3 = "usb3"
PERDA_QUE_SE_MOSTRA = 0.05
MARCA_SEM_COMPARACAO = 12
PESO_DO_RITMO_NOVO = 0.1
_RITMO_LONGE_DO_USB3: dict[str, float] = {}


def adaptadores_ao_lado_do_usb3() -> set[str]:
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations.ruido_do_usb3 import RUIDO

    return {nome_do_jogador.mac(e) for e in RUIDO.adaptadores(esperar=False)}


def perdas_para_o_usb3(cena: dict[str, Any], ruidosos: set[str]) -> dict[str, int]:
    perdas: dict[str, int] = {}
    for lug in cena.get("lugares") or ():
        lid = str(lug["id"])
        for a in _moradores(cena, lid):
            if a.get("tipo") != "controle" or not _no_ar(a) or a.get("usb"):
                continue
            uid, hz = str(a["id"]), a.get("hz_mov")
            ritmo = float(hz) if isinstance(hz, int | float) and not isinstance(hz, bool) else 0.0
            de_costume = _RITMO_LONGE_DO_USB3.get(uid)
            if lid not in ruidosos:
                if ritmo > 0:
                    _RITMO_LONGE_DO_USB3[uid] = ritmo if de_costume is None else (
                        (1 - PESO_DO_RITMO_NOVO) * de_costume + PESO_DO_RITMO_NOVO * ritmo)
                continue
            perda = 1 - ritmo / de_costume if ritmo > 0 and de_costume else 0.0
            perdas[uid] = round(100 * perda) if perda >= PERDA_QUE_SE_MOSTRA else 0
    return perdas


def titulo_do_usb3() -> str:
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations.dicas_da_conexao import TITULO_DO_USB3

    return TITULO_DO_USB3


def fala_do_usb3(perda: int) -> str:
    return f"{titulo_do_usb3()} tira {perda}% do ritmo" if perda else titulo_do_usb3()


def reparticao_da_cena(cena: dict[str, Any]) -> Any:
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations import plano_de_radio

    ruidosos = adaptadores_ao_lado_do_usb3()
    planos = {}
    pedem: list[str] = []
    for lug in cena.get("lugares", ()):
        lid = str(lug["id"])
        controles = _controles_no_radio(cena, lid)
        pedem += [str(a["id"]) for a in controles if a.get("pede_ponte")]
        planos[lid] = plano_de_radio.PlanoDoAdaptador(
            endereco=lid, com_ruido=lid in ruidosos,
            orcamento=OrcamentoDoAdaptador(
                adaptador=lid, n_max=n_max_do_lugar(cena, lid),
                controles=tuple(ControleNoAr(str(a["id"]), ponte=a.get("ponte"))
                                for a in controles)))
    return plano_de_radio.repartir_a_formacao(
        planos, pedem_ponte=pedem,
        atras_de_hub=[str(g["id"]) for g in cena.get("lugares", ()) if g.get("hub")],
        varrendo=[str(g["id"]) for g in cena.get("lugares", ()) if g.get("varrendo")])


def _fala_do_assento(assento: Any, conta: Any, frases: tuple[str, str, str],
                     cena: dict[str, Any]) -> tuple[str, str]:
    pedidos = conta.pedidos or len(conta.assentos)
    dica = DICA_DA_FALTA.format(
        pedidos=f"{pedidos} adaptador{'es' if pedidos != 1 else ''}")
    if assento.origem in conta.trocar_de_porta:
        return FALA_DA_PORTA, dica
    if not assento.destino:
        um, varios, _ = frases
        return (um if conta.faltam == 1 else varios).format(n=conta.faltam), dica
    lugar = next(g for g in cena.get("lugares", ()) if str(g["id"]) == assento.destino)
    return frases[2].format(lugar=_titulo_do_lugar(lugar)), f"{dica} {DICA_DO_ASSENTO}"


def dica_da_fala(fala: tuple[str, str]) -> str:
    return f"{fala[0]}. {fala[1]}"


def com_a_falta(cena: dict[str, Any], opcao: str | None = None) -> dict[str, Any]:
    escolhida = OPCAO_DA_FALTA if opcao is None else opcao
    if not escolhida:
        return cena
    conta = reparticao_da_cena(cena)
    falas = {a.uniq: _fala_do_assento(a, conta, FALAS_DA_FALTA[escolhida], cena)
             for a in conta.assentos if not a.fica}
    for ap in cena.get("aparelhos", ()):
        if ap.get("pelo_motor") == QUEDA_PASSOU_DO_PRAZO and str(ap["id"]) not in falas:
            falas[str(ap["id"])] = (FALA_DO_PRAZO, DICA_DO_PRAZO)
    return {**cena, "falas_da_falta": falas}


def _pontes(cena: dict[str, Any], lid: str) -> list[dict[str, Any]]:
    moradores = [a for a in _moradores(cena, lid)
                 if a.get("tipo") == "controle" and a.get("ponte")]
    return sorted(moradores, key=lambda a: (bool(a.get("alem")),
                                            a.get("ordem_da_vaga", len(moradores))))


def _ocupado(cena: dict[str, Any]) -> bool:
    return bool(cena.get("ocupado"))


def _canais_de(cena: dict[str, Any], lid: str) -> int | None:
    faixas = [v for v in cena.get("evitados", ()) if v.get("lugar") == lid]
    if not faixas and not cena.get("canais_medidos", {}).get(lid, False):
        return None
    return CANAIS_DO_BT - sum(int(v["fim"]) - int(v["ini"]) for v in faixas)


def _nivel_da_linha(ap: dict[str, Any], cena: dict[str, Any], com_hz: bool) -> str:
    if com_hz:
        return nivel_do_movimento(ap.get("hz_mov"))
    return str((cena.get("niveis") or {}).get(str(ap.get("id")), ""))


def _dica_do_movimento_da_linha(ap: dict[str, Any], cena: dict[str, Any], nivel: str) -> str:
    return (cena.get("dicas") or {}).get(str(ap.get("id"))) or DICA_DO_MOVIMENTO[nivel]


def _hz_da_ponte(ap: dict[str, Any]) -> str:
    if "hz_ponte" not in ap:
        return _hz(HZ_DA_PONTE)
    if ap.get("ponte_pausada") or ap.get("ponte_cedendo"):
        return ""
    return _hz(ap.get("hz_ponte"))


_PONTE_CEDEU_EM: dict[str, float] = {}


def _hz_da_ponte_seguro(ap: dict[str, Any], agora: float) -> str:
    uid = str(ap.get("id"))
    texto = _hz_da_ponte(ap)
    if "hz_ponte" not in ap:
        return texto
    if ap.get("ponte_pausada") or ap.get("ponte_cedendo"):
        _PONTE_CEDEU_EM[uid] = agora
        return ""
    cedeu = _PONTE_CEDEU_EM.get(uid)
    if cedeu is not None and agora - cedeu < SEGURA_O_NIVEL_S:
        return ""
    _PONTE_CEDEU_EM.pop(uid, None)
    return texto


def leva_a_vibracao(ap: dict[str, Any]) -> bool:
    return ap.get("ponte") == "haptica" or (
        ap.get("ponte") == "som" and bool(ap.get("haptica_no_ar")))


def espera_a_ponte(ap: dict[str, Any]) -> bool:
    return (ap.get("tipo") == "controle" and bool(ap.get("pede_ponte")) and not ap.get("ponte")
            and _no_ar(ap) and not ap.get("esperando"))


NADA_TOCANDO = "nada tocando neste controle agora"


def por_que_sem_ponte(ap: dict[str, Any]) -> str:
    return _maiuscula(str(ap.get("sem_ponte") or NADA_TOCANDO))


def colunas_ligadas(ap: dict[str, Any]) -> frozenset[str]:
    if not _no_ar(ap) or ap.get("esperando"):
        return frozenset()
    if ap.get("tipo") != "controle":
        return frozenset(COLUNAS_DO_TIPO.get(str(ap.get("tipo")), ()))
    ligadas = {"entrada"}
    if ap.get("giro", True):
        ligadas.add("giro")
    if ap.get("mic"):
        ligadas.add("mic")
    if ap.get("ponte") == "som":
        ligadas.add("som")
    if leva_a_vibracao(ap):
        ligadas.add("vibra")
    return frozenset(ligadas)


def hz_parado(ap: dict[str, Any], chave: str) -> str:
    return _hz(0) if chave in ("som", "vibra") and ap.get("pede_ponte") else ""


def _hz_da_coluna(ap: dict[str, Any], chave: str) -> str:
    if chave in ("entrada", "giro"):
        return _hz(ap.get("hz_mov"))
    if chave == "mic":
        return _hz(ap.get("hz_voz"))
    return _hz_da_ponte(ap)


def _a_coluna(ap: dict[str, Any], cena: dict[str, Any], chave: str, rotulo: str, icone: str,
              ligada: bool, com_hz: bool) -> str:
    aid = _x(ap["id"])
    controle = ap.get("tipo") == "controle" and _no_ar(ap) and not ap.get("esperando")
    nome = _x(nome_na_conexoes(ap))
    classes = f"coluna {chave}" + ("" if ligada else " off")
    hz = ""
    if controle:
        texto = (_x(_hz_da_coluna(ap, chave)) or TRAVESSAO) if (com_hz and ligada) else (
            (hz_parado(ap, chave) or TRAVESSAO) if com_hz else "")
        hz = (f'<span class="hz" data-campo="{CAMPO_DA_COLUNA[chave]}" data-alvo="{aid}">'
              f'{texto}</span>')
    elif not ligada:
        hz = f'<span class="hz">{TRAVESSAO}</span>'
    estado = ("ligad" if ligada else "desligad") + ("a" if rotulo.endswith(("a", "ão")) else "o")
    de_quem = f" de {nome}" if ap.get("nome") or ap.get("cor_nome") else ""
    if chave == "entrada" and controle:
        nivel = _nivel_da_linha(ap, cena, com_hz)
        dica = _dica_do_movimento_da_linha(ap, cena, nivel)
        no_nivel = f' data-nivel="{nivel}"' if nivel else ""
        return (f'<span class="{classes}" data-campo="hz-nivel" data-hef-alvo="atributo" '
                f'data-hef-atributo="data-nivel" data-alvo="{aid}"{no_nivel}>'
                '<span class="nivel" role="img" data-campo="hz-dica" data-hef-alvo="atributo" '
                f'data-hef-atributo="data-dica" data-alvo="{aid}" data-dica="{_x(dica)}">'
                f'{_ic(icone)}</span>{hz}</span>')
    if chave == "mic" and controle:
        return (f'<button class="{classes} selo-mic" aria-pressed="{str(ligada).lower()}" '
                f'aria-label="Microfone{de_quem}" data-dica="Microfone" '
                f'data-gesto="custo-mic" data-alvo="{aid}">{_ic(icone)}{hz}</button>')
    alem = " alem" if chave in ("som", "vibra") and ligada and ap.get("alem") else ""
    passou = ": passou do limite, pode engasgar" if alem else ""
    if chave in ("som", "vibra") and not ligada and espera_a_ponte(ap):
        alem = " aguarda"
        passou = "" if ap.get("sem_ar") else f": {_x(por_que_sem_ponte(ap))}"
    return (f'<span class="{classes}{alem}" role="img" aria-label="{rotulo}{de_quem}: {estado}" '
            f'data-dica="{rotulo}{passou}" data-alvo="{aid}">{_ic(icone)}{hz}</span>')


def _linha_do_controle(ap: dict[str, Any], cena: dict[str, Any], com_hz: bool) -> str:
    ligadas = colunas_ligadas(ap)
    colunas = "".join(_a_coluna(ap, cena, chave, rotulo, icone, chave in ligadas, com_hz)
                      for chave, rotulo, icone in COLUNAS_DA_LINHA)
    fala = (cena.get("falas_da_falta") or {}).get(str(ap["id"]))
    if fala is not None:
        colunas += (f'<span class="falta" data-dica="{_x(dica_da_fala(fala))}">'
                    f'{_x(fala[0])}</span>')
    return colunas


def _tem_menu(ap: dict[str, Any]) -> bool:
    return not ap.get("esperando") and ap.get("tipo") not in SO_OCUPA_A_PORTA


def _pode_esquecer(ap: dict[str, Any]) -> bool:
    return _tem_menu(ap) and not ap.get("nao_conectou")


def _tem_x(ap: dict[str, Any]) -> bool:
    return bool(ap.get("nao_conectou")) and not ap.get("esperando")


def _o_menu(ap: dict[str, Any]) -> str:
    if not _tem_menu(ap):
        return ""
    nome = _quem_se_esquece(ap)
    verbo = ESQUECER if _pode_esquecer(ap) else TIRAR_A_LINHA
    dica = f"{verbo} {nome}".strip() if _pode_esquecer(ap) else verbo
    return (f'<button class="menu-da-linha" data-dica="{_x(dica)}" aria-label="{_x(dica)}" '
            f'aria-haspopup="true" data-gesto="aparelho-menu" data-alvo="{_x(ap["id"])}" '
            f'data-lugar="{_x(ap.get("lugar") or "")}">{_ic("x")}</button>')


def html_da_linha(ap: dict[str, Any], cena: dict[str, Any], com_hz: bool = False) -> str:
    aid = _x(ap["id"])
    esperando = bool(ap.get("esperando"))
    arrasta = not ap.get("fixo") and not esperando and ap.get("tipo") not in SO_OCUPA_A_PORTA
    nome = str(ap.get("nome") or "")
    rotulo = str(ap.get("rotulo") or "")
    tipo = str(ap.get("tipo"))
    controle = tipo == "controle"
    quem = "controle" if controle else PALAVRA_DO_TIPO.get(tipo, tipo)
    le = _x(f"{nome_na_conexoes(ap) or rotulo}, {quem}")
    if arrasta:
        abre = (f'<div class="linha" data-id="{aid}" data-alvo="{aid}" draggable="true" '
                f'tabindex="0" role="group" aria-label="{le} — Enter para mudar de adaptador">')
    else:
        estado = (" esperando" if esperando else " nao-conectou" if ap.get("nao_conectou")
                  else " desligado no-cabo" if ap.get("desligado") and ap.get("usb")
                  else " desligado" if ap.get("desligado") else "")
        dica = ("" if not ap.get("desligado") else
                ' data-dica="Pareado neste adaptador, ligado no USB agora"' if ap.get("usb")
                else ' data-dica="Pareado neste adaptador, fora do ar"')
        abre = (f'<div class="linha{estado}" data-id="{aid}" '
                f'data-alvo="{aid}" aria-label="{le}"{dica}>')
    desenho = _desenho_de(ap)
    sem_nome = nome_sem_dono(ap.get("cor_nome")) if controle else rotulo
    campo = ('<span class="quem">'
             f'<input class="nome" value="{_x(nome)}" placeholder="{_x(sem_nome)}" '
             'aria-label="Nome deste aparelho" data-dica="Clique para renomear; arraste para mover" '
             f'draggable="true" data-gesto="aparelho-renomear" data-alvo="{aid}"></span>')
    if esperando:
        gesto = gesto_de_parear(ap)
        dica = _x(re.sub(r"</?b>", "", _como_se_pareia(ap)))
        fala = f'<span class="segure">{_x(gesto)}</span>' if gesto else ""
        return (abre + desenho + campo + f'<div class="features solta" data-dica="{dica}">{fala}'
                '</div></div>')
    if ap.get("nao_conectou"):
        fixo = (f'<span class="quem"><span class="nome-fixo">{_x(nome_na_conexoes(ap))}'
                '</span></span>')
        abre_o_painel = ' data-abre="conectar"' if controle else ""
        refaz = bool(ap.get("pareado_aqui"))
        gesto = "parear-de-novo" if refaz else "tentar-de-novo"
        dica = ("Esquece o pareamento antigo e pareia de novo neste adaptador" if refaz
                else "Conectar de novo neste adaptador")
        return (abre + desenho + fixo + '<div class="features solta">'
                f'<span class="ar-selo sofrendo nao-conectou" role="img" data-dica="{NAO_CONECTOU}" '
                f'aria-label="{NAO_CONECTOU}"></span>'
                f'<button class="btn tentar" data-dica="{dica}" '
                f'data-gesto="{gesto}" data-alvo="{_x(ap.get("lugar") or "")}" '
                f'data-linha="{aid}"{abre_o_painel}>{PAREAR}</button></div>'
                + _o_menu(ap) + '</div>')
    if tipo == "outro" and not ap.get("tipo_do_usuario"):
        return _linha_sem_tipo(ap, abre, le, nome, rotulo, aid)
    return (abre + desenho + campo
            + f'<div class="features">{_linha_do_controle(ap, cena, com_hz)}</div>'
            + _o_menu(ap) + "</div>")


def _linha_sem_tipo(ap: dict[str, Any], abre: str, le: str, nome: str, rotulo: str,
                    aid: str) -> str:
    quem = _x(f"{nome or 'Aparelho'}, sem tipo")
    abre = abre.replace(f'aria-label="{le}', f'aria-label="{quem}', 1)
    pergunta = (f'<a class="tipo-qual" href="#tipo-do-aparelho" data-alvo="{aid}" '
                f'data-dica="{SEM_TIPO_DICA}. Clique e escolha o que ele é">?</a>')
    campo = ('<span class="quem">'
             f'<input class="nome" value="{_x(nome)}" placeholder="{_x(rotulo or SEM_NOME)}" '
             'aria-label="Nome deste aparelho" data-dica="Clique para renomear; arraste para mover" '
             f'draggable="true" data-gesto="aparelho-renomear" data-alvo="{aid}"></span>')
    return (abre + pergunta + campo
            + f'<div class="features">{_linha_do_controle(ap, {}, False)}</div>'
            + _o_menu(ap) + '</div>')


def _avisos_do_lugar(lug: dict[str, Any]) -> dict[str, str]:
    avisos = {}
    if lug.get("junto"):
        avisos["junto"] = _x(_maiuscula(str(lug["junto"])) + ".")
    if lug.get("usb3"):
        avisos["usb3"] = _x(USB3_AO_LADO)
    return avisos


def _marcas_de_onde(lug: dict[str, Any], cena: dict[str, Any]) -> str:
    partes = []
    aceso = " aceso" if lug.get("varrendo") else ""
    partes.append(f'<span class="marca varrendo{aceso}" role="img" data-dica="{MARCA_VARRENDO}" '
                  f'aria-label="{MARCA_VARRENDO}" data-campo="radio-varrendo" '
                  'data-hef-alvo="classe" data-hef-classe="aceso" data-hef-quando="sim">'
                  f'{_ic("varrendo")}</span>')
    for classe, dica in _avisos_do_lugar(lug).items():
        partes.append(f'<span class="marca {classe}" role="img" data-dica="{dica}" '
                      f'aria-label="{dica}">{_ic("aviso")}</span>')
    for ap in _moradores(cena, str(lug["id"])):
        if ap.get("esperando"):
            partes.append(_o_que_segurar(ap))
    partes.append(ESPERA_DA_BUSCA.format(desenho=_silhueta({})))
    return '<span class="onde">' + "".join(partes) + "</span>"


ESPERA_DA_BUSCA = (
    '<span class="espera busca" data-alvo="" '
    f'data-dica="{SEGURE} no controle até a luz piscar.">{{desenho}}{SEGURE}</span>')


def _o_que_segurar(ap: dict[str, Any]) -> str:
    gesto = gesto_de_parear(ap)
    quem = nome_na_conexoes(ap) or PALAVRA_DO_TIPO.get(str(ap.get("tipo")), "controle")
    dica = (f"{gesto} no {quem} até a luz piscar." if gesto
            else re.sub(r"</?b>", "", _como_se_pareia(ap)))
    return (f'<span class="espera" data-alvo="{_x(ap["id"])}" data-dica="{_x(dica)}">'
            f'{_desenho_de(ap)}{_x(gesto)}</span>')


def _a_espera_da_ponte(cena: dict[str, Any], lid: str) -> list[dict[str, Any]]:
    return [a for a in _moradores(cena, lid) if espera_a_ponte(a)]


def fala_da_lotacao(lug: dict[str, Any], cena: dict[str, Any]) -> str:
    lid = str(lug["id"])
    partes = [f"{len(_pontes(cena, lid))} de {n_max_do_lugar(cena, lid)} com som e vibração"]
    canais = _canais_de(cena, lid)
    if canais is not None:
        partes.append(f"{canais} de {CANAIS_DO_BT} canais")
    return " · ".join(partes)


def _lotacao_do_lugar(lug: dict[str, Any], cena: dict[str, Any]) -> str:
    lid = str(lug["id"])
    pontes = _pontes(cena, lid)
    maximo = n_max_do_lugar(cena, lid)
    esperam = _a_espera_da_ponte(cena, lid)
    vagas = []
    for i in range(max(maximo, len(pontes))):
        ap = pontes[i] if i < len(pontes) else None
        k = i - len(pontes)
        espera = esperam[k] if ap is None and 0 <= k < len(esperam) else None
        classe = ("cheia" if ap else "aguarda" if espera else "livre") + (
            " alem" if i >= maximo else "") + (" reservada" if ap and ap.get("esperando") else "")
        ap = ap or espera
        tinta = f' style="--p:{_x(_cor_de(ap))}"' if ap else ""
        vagas.append(f'<i class="{classe}"{tinta}></i>')
        if i == maximo - 1 and len(pontes) > maximo:
            vagas.append('<b class="teto"></b>')
    fala = _x(fala_da_lotacao(lug, cena))
    passou = " passou" if len(pontes) > maximo else ""
    return (f'<span class="lotacao{passou}" tabindex="0" role="img" aria-label="{fala}" '
            f'data-dica="{fala}" data-alvo="{_x(lid)}">{_ic("som")}'
            f'<span class="vagas">{"".join(vagas)}</span></span>')


NADA_NO_ADAPTADOR = "Nenhum aparelho neste adaptador"
QUEM_FUNCIONA_MELHOR = "Quem funciona melhor aqui"


def _quem_mora_a_vista(cena: dict[str, Any], lid: str) -> list[dict[str, Any]]:
    return [a for a in _moradores(cena, lid) if a.get("tipo") not in SO_OCUPA_A_PORTA]


def _tem_lampada(cena: dict[str, Any], lid: str) -> bool:
    return bool(cena.get("proposta") and cena["proposta"].get("destino") == lid)


def _lugar_vazio(cena: dict[str, Any], lid: str) -> bool:
    return (not _quem_mora_a_vista(cena, lid) and not _tem_lampada(cena, lid)
            and cena.get("destino_do_conectar") != lid)


def o_lugar_aberto(cena: dict[str, Any], *, pelo_ligado: bool = True) -> str:
    ids = [str(lug["id"]) for lug in cena.get("lugares") or ()]
    fechados = {str(x) for x in cena.get("fechados") or ()}
    abertos = [i for i in ids if i not in fechados]
    ligado = (next((i for i in abertos if _controles_no_radio(cena, i)), "")
              if pelo_ligado else "")
    for quem in (str(cena.get("aberto") or ""), ligado, str(cena.get("destino_da_central") or "")):
        if quem in abertos:
            return quem
    return next((i for i in abertos if not _lugar_vazio(cena, i)), "")


def lugares_fechados(cena: dict[str, Any]) -> frozenset[str]:
    lugares = [str(lug["id"]) for lug in cena.get("lugares") or ()]
    if len(lugares) < 2:
        return frozenset()
    return frozenset(lugares) - {o_lugar_aberto(cena)}


def html_do_lugar(lug: dict[str, Any], cena: dict[str, Any], com_hz: bool = False) -> str:
    lid = _x(lug["id"])
    pontes = _pontes(cena, str(lug["id"]))
    moradores = _quem_mora_a_vista(cena, str(lug["id"]))
    ocupado = _ocupado(cena)
    apagado = (f'{" apagado" if ocupado else ""}" aria-disabled="{str(ocupado).lower()}" '
               'data-campo="radio-ocupado" data-hef-alvo="classe" data-hef-classe="apagado" '
               'data-hef-atributo="aria-disabled')
    lampada = ""
    if _tem_lampada(cena, str(lug["id"])):
        lampada = (f'<button class="lampada{apagado}" data-dica="{QUEM_FUNCIONA_MELHOR}" '
                   f'aria-label="{QUEM_FUNCIONA_MELHOR}" data-gesto="sugerir-alocacao" '
                   f'data-alvo="{lid}">{_ic("lampada")}{QUEM_FUNCIONA_MELHOR}</button>')
    vazio = _lugar_vazio(cena, str(lug["id"]))
    unica = len(cena.get("lugares") or ()) == 1
    aberto = (unica or str(lug["id"]) not in lugares_fechados(cena)) and not vazio
    cor = cor_do_adaptador(cena, str(lug["id"]))
    classes = ["lugar", f"cor-{cor}"]
    if len(pontes) > n_max_do_lugar(cena, str(lug["id"])):
        classes.append("cheio")
    if any(a.get("esperando") for a in moradores):
        classes.append("esperando")
    elif lug.get("nao_conectou"):
        classes.append("nao-conectou")
    if lug.get("conectando"):
        classes.append("buscando")
    if aberto:
        classes.append("aberto")
    ver = "Aparelhos deste adaptador" if aberto else "Ver os aparelhos deste adaptador"
    nome = str(lug.get("nome") or "")
    largura = max(len(nome or NOMEAR) + 2, 10)
    chegou = " ".join(sorted(_x(c) for c in lug.get("chegou") or ()))
    if vazio:
        ver = NADA_NO_ADAPTADOR
    seta = "" if unica else (
        f'<button class="abre-lugar" aria-expanded="{str(aberto).lower()}" data-dica="{ver}" '
        f'aria-label="{ver}" data-gesto="abrir-adaptador" data-alvo="{lid}"'
        '><span aria-hidden="true">▾</span></button>')
    arrasta = "" if unica else (
        ' draggable="true" data-hef-ordem=".lugar" data-hef-ordem-entrega="rd-reordenar" '
        'data-dica="Arraste para mudar a ordem"')
    topo = (
        f'<div class="lugar-topo"{arrasta}>' + seta
        + f'<span class="lugar-ico">{_ic("hub" if lug.get("hub") else "placa")}</span>'
        + f'<input class="lugar-nome cor-{cor}" '
        f'value="{_x(nome)}" placeholder="{NOMEAR}" '
        f'aria-label="Nome deste adaptador" style="width:{largura}ch" '
        f'data-gesto="adaptador-renomear" data-alvo="{lid}">'
        + _marcas_de_onde(lug, cena)
        + _lotacao_do_lugar(lug, cena) + "</div>")
    linhas = "".join(html_da_linha(ap, cena, com_hz) for ap in moradores)
    diz = ("" if moradores else f"<span>{NADA_NO_ADAPTADOR}</span>") + "".join(
        f'<span class="motivo">{dica}</span>' for dica in _avisos_do_lugar(lug).values())
    fila = f'<div class="soltar-fila">{diz}{lampada}</div>' if diz or lampada else ""
    corpo = f'<div class="aparelhos" data-alvo="{lid}">{linhas}{fila}</div>'

    return (f'<div class="{" ".join(classes)}" data-id="{lid}" data-alvo="{lid}" '
            f'data-chegou="{chegou}" data-campo="radio-conectando" data-hef-alvo="classe" '
            f'data-hef-classe="buscando" data-hef-quando="sim">' + topo + corpo + "</div>")


def _como_se_pareia(ap: dict[str, Any]) -> str:
    gesto = gesto_de_parear(ap)
    if gesto:
        return f"Depois, segure <b>{_x(gesto.removeprefix('Segure '))}</b> até a luz piscar."
    tipo = str(ap.get("tipo"))
    palavra = "controle" if tipo == "controle" else PALAVRA_DO_TIPO.get(tipo, "aparelho")
    artigo = ARTIGO_DO_TIPO.get(tipo, "o")
    return f"Depois, ponha {artigo} {_x(palavra)} para parear."


def pergunta_de_mover(ap: dict[str, Any], destino: dict[str, Any], cena: dict[str, Any]) -> str:
    feminino = ARTIGO_DO_TIPO.get(str(ap.get("tipo"))) == "a"
    cheio = (ap.get("tipo") == "controle" and ap.get("ponte")
             and len(_pontes(cena, str(destino["id"])))
             >= n_max_do_lugar(cena, str(destino["id"])))
    return (f"Mover {como_se_chama(ap)} para {como_se_chama_o_lugar(destino)}?<br>"
            f"Só {'esta' if feminino else 'este'} sai daqui. {_como_se_pareia(ap)}"
            + (" Lá o som pode engasgar." if cheio else ""))


def _moldes_de_pergunta(cena: dict[str, Any]) -> str:
    todos = {str(lug["id"]): lug for lug in cena.get("lugares", ())}
    lugares = {lid: lug for lid, lug in todos.items() if lug.get("sabido", True)}
    moldes = []
    for ap in cena.get("aparelhos", ()):
        if ap.get("fixo") or ap.get("esperando") or ap.get("tipo") in SO_OCUPA_A_PORTA:
            continue
        for lid, destino in lugares.items():
            if lid == ap.get("lugar"):
                continue
            moldes.append(f'<template class="pergunta-molde" data-alvo="{_x(ap["id"])}" '
                          f'data-destino="{_x(lid)}" data-sim="Mover">'
                          f'{pergunta_de_mover(ap, destino, cena)}</template>')
    pedido = cena.get("pedido")
    if pedido:
        ap = next((a for a in cena.get("aparelhos", ()) if a["id"] == pedido.get("uniq")), None)
        origem = lugares.get(str(pedido.get("lugar")))
        vagas = [v for v in pedido.get("vagas") or () if v in lugares]
        cedo = any(v in todos and v not in lugares for v in pedido.get("vagas") or ())
        o_que = "a vibração" if pedido.get("tipo") in ("vibracao", "haptica") else "o som"
        if ap is not None and origem is not None and not cedo:
            chave = _x(f'{pedido.get("uniq")}|{pedido.get("lugar")}')
            if vagas:
                destino = lugares[vagas[0]]
                moldes.append(
                    f'<template class="pergunta-molde" data-pedido="{chave}" '
                    f'data-alvo="{_x(ap["id"])}" data-destino="{_x(destino["id"])}" '
                    f'data-sim="Mover e ligar" data-outro="Ligar aqui">'
                    f'{_maiuscula(como_se_chama_o_lugar(origem))} já tem '
                    f'{quantos_com_som(n_max_do_lugar(cena, str(origem["id"])))}.'
                    f'<br>Mover {como_se_chama(ap)} para '
                    f'{como_se_chama_o_lugar(destino)} e ligar lá?</template>')
            else:
                moldes.append(
                    f'<template class="pergunta-molde" data-pedido="{chave}" '
                    f'data-alvo="{_x(ap["id"])}" data-destino="" data-sim="" data-outro="Ligar">'
                    f'Todas as entradas já têm '
                    f'{quantos_com_som(n_max_do_lugar(cena, str(origem["id"])))}.'
                    f'<br>Ligar {o_que} mesmo assim? Pode engasgar.</template>')
    return "".join(moldes)


def _quem_se_esquece(ap: dict[str, Any]) -> str:
    if ap.get("tipo") == "controle" and not (ap.get("nome") or ap.get("cor_nome")):
        return "este controle"
    return nome_na_conexoes(ap) or str(ap.get("rotulo") or "")


def pergunta_de_esquecer(ap: dict[str, Any]) -> str:
    nome = _quem_se_esquece(ap)
    return f"{ESQUECER} {nome}?" if nome else f"{ESQUECER}?"


def _moldes_de_esquecer(cena: dict[str, Any]) -> str:
    lugares = {str(lug["id"]): lug for lug in cena.get("lugares", ()) if lug.get("sabido", True)}
    moldes = []
    for ap in cena.get("aparelhos", ()):
        if not _tem_menu(ap):
            continue
        lug = lugares.get(str(ap.get("lugar")))
        if lug is None:
            continue
        alvo, lid = _x(ap["id"]), _x(lug["id"])
        if _pode_esquecer(ap):
            titulo = _x(pergunta_de_esquecer(ap))
            itens = [("x", ESQUECER, f'data-gesto="confirmar-esquecer" data-alvo="{alvo}" '
                                     f'data-destino="{lid}" data-lugar="{lid}"')]
        elif _tem_x(ap):
            titulo = _x(nome_na_conexoes(ap) or str(ap.get("rotulo") or ""))
            itens = [("x", TIRAR_A_LINHA, f'data-gesto="dispensar-linha" data-alvo="{alvo}" '
                                          f'data-lugar="{lid}"')]
        else:
            continue
        moldes.append(f'<template class="painel-molde" data-painel="menu" '
                      f'data-alvo="{alvo}|{lid}" data-titulo="{titulo}">'
                      + _botoes(itens, "btn apaga") + '</template>')
    return "".join(moldes)


def _botoes(itens: list[tuple[str, str, str]], classe: str = "btn") -> str:
    return ('<div class="escolha">' + "".join(
        f'<button class="{classe}" {attrs}>{_ic(ic) if ic else ""}{_x(rot)}</button>'
        for ic, rot, attrs in itens) + "</div>")


def grade_do_o_que_e(alvo: str) -> str:
    _, rotulos = _tipos_de_radio()
    glifos = {tipo: glifo_do_tipo(tipo) for tipo in rotulos}
    return ('<div class="escolha grade-o-que-e">' + "".join(
        f'<button class="btn" data-gesto="vizinho-o-que-e" data-alvo="{_x(alvo)}" '
        f'value="{_x(tipo)}">{_ic(glifos[tipo], "ds" if glifos[tipo] == "ds" else "")}'
        f'<span>{_x(rotulo)}</span></button>'
        for tipo, rotulo in rotulos.items()) + "</div>")


def _moldes_de_painel(cena: dict[str, Any]) -> str:
    lugares = list(cena.get("lugares", ()))
    moldes = []
    movidos = [a for a in cena.get("aparelhos", ())
               if not a.get("fixo") and not a.get("esperando")
               and a.get("tipo") not in SO_OCUPA_A_PORTA]
    for lug in lugares:
        lid = str(lug["id"])
        vem = [(("ds" if a.get("tipo") == "controle"
                 else glifo_do_tipo(a.get("tipo"))),
                nome_na_conexoes(a),
                f'data-aparelho="{_x(a["id"])}" data-destino="{_x(lid)}"')
               for a in movidos if a.get("lugar") != lid]
        titulo = ("Quem vem para " + (lug.get("nome") or ("a " + str(lug.get("entrada") or "")))
                  + "?") if vem else "Nada para trazer"
        moldes.append(f'<template class="painel-molde" data-painel="quem-vem" '
                      f'data-alvo="{_x(lid)}" data-titulo="{_x(titulo)}">'
                      f'{_botoes(vem) if vem else ""}</template>')
    for ap in movidos:
        itens = [("hub" if d.get("hub") else "placa",
                  f'{_titulo_do_lugar(d)} · com som {len(_pontes(cena, str(d["id"])))} de '
                  f'{n_max_do_lugar(cena, str(d["id"]))}',
                  f'data-aparelho="{_x(ap["id"])}" data-destino="{_x(d["id"])}"')
                 for d in lugares if d["id"] != ap.get("lugar")]
        titulo = f'Para onde vai {nome_na_conexoes(ap)}?'
        moldes.append(f'<template class="painel-molde" data-painel="para-onde" '
                      f'data-alvo="{_x(ap["id"])}" data-titulo="{_x(titulo)}">'
                      f'{_botoes(itens)}</template>')
    for viz in _vizinhos_sem_rede(cena):
        moldes.append(f'<template class="painel-molde" data-painel="o-que-e" '
                      f'data-alvo="{_x(viz["id"])}" data-titulo="O que é este rádio?">'
                      f'{grade_do_o_que_e(str(viz["id"]))}</template>')
    busca = _onde_espera(lugares, list(cena.get("aparelhos") or ()))
    ruidosos = adaptadores_ao_lado_do_usb3() if lugares else set()
    limpos = [lug for lug in lugares if str(lug["id"]) not in ruidosos]
    destino = busca or cena.get("destino_do_conectar") or (
        (limpos or lugares)[0]["id"] if lugares else "")

    def chip(lug: dict[str, Any]) -> str:
        lid = str(lug["id"])
        aceso = str(lid == destino).lower()
        com_som = f"Com som: {len(_pontes(cena, lid))} de {n_max_do_lugar(cena, lid)}"
        ao_lado = lid in ruidosos
        dica = f"{titulo_do_usb3()} · {com_som}" if ao_lado else com_som
        return (f'<button class="op{" usb3" if ao_lado else ""}" aria-pressed="{aceso}" '
                f'data-dica="{_x(dica)}" '
                f'data-gesto="escolher-adaptador" data-alvo="{_x(lid)}">'
                f'{_ic("pendrive") if ao_lado else ""}{_x(_titulo_do_lugar(lug))}</button>')

    chips = "".join(chip(lug) for lug in lugares)
    achados = html_dos_achados(
        [a for a in cena.get("perto", ()) if a.get("adaptador") == destino])
    moldes.append(_molde_do_conectar(cena, chips, achados))
    return "".join(moldes)


GRUPOS_DO_PAREAR: tuple[tuple[str, str, frozenset[str]], ...] = (
    ("controles", "Controles", frozenset({"controle", "gamepad"})),
    ("som", "Som", frozenset({"fone", "caixa", "tv"})),
    ("entrada", "Entrada", frozenset({"teclado", "mouse", "entrada"})),
    ("outros", "Outros aparelhos", frozenset()),
)
DESENHOS_DO_PAREAR = {
    "tv": ("tv", "TV"), "computador": ("computador", "Computador"),
    "pulseira": ("pulseira", "Pulseira"), "balanca": ("balanca", "Balança"),
    "saude": ("saude", "Saúde"), "luz": ("luminaria", "Lâmpada"),
}
GLIFO_SEM_TIPO = "bluetooth"
DEGRAUS_DO_SINAL = (-80, -67, -55)
BARRAS_DO_SINAL = len(DEGRAUS_DO_SINAL) + 1


def barras_do_sinal(dbm: object) -> str:
    if not isinstance(dbm, (int, float)) or isinstance(dbm, bool):
        return ""
    acesas = 1 + sum(dbm > degrau for degrau in DEGRAUS_DO_SINAL)
    dica = f"Sinal: {int(dbm)} dBm"
    barras = "".join('<i class="on"></i>' if k < acesas else "<i></i>"
                     for k in range(BARRAS_DO_SINAL))
    return (f'<span class="sinal" role="img" aria-label="{dica}" data-dica="{dica}" '
            f'data-barras="{acesas}">{barras}</span>')


def desenho_do_achado(a: dict[str, Any]) -> tuple[str, str, str]:
    desenho = str(a.get("desenho") or a.get("tipo") or "outro")
    grupo = next((g for g, _, tipos in GRUPOS_DO_PAREAR if desenho in tipos), "outros")
    if desenho in DESENHOS_DO_PAREAR:
        return (*DESENHOS_DO_PAREAR[desenho], grupo)
    if desenho == "controle":
        return "ds", "Controle", grupo
    if desenho == "outro" or desenho not in GLIFO_DO_TIPO:
        return GLIFO_SEM_TIPO, SEM_TIPO, grupo
    return GLIFO_DO_TIPO[desenho], _maiuscula(PALAVRA_DO_TIPO.get(desenho, desenho)), grupo


def _html_do_achado(a: dict[str, Any]) -> str:
    glifo, dito, grupo = desenho_do_achado(a)
    nome = str(a.get("nome") or "")
    sub = f'<span class="tipo">{_x(dito)}</span>' if dito.lower() != nome.lower() else ""
    gesto, verbo = (("conectar-aparelho", "Conectar") if a.get("conhecido")
                    else ("parear-aparelho", "Parear"))
    return (f'<div class="achado" data-alvo="{_x(a["id"])}" data-grupo="{grupo}">'
            f'<span class="tile">{_ic(glifo, "ds" if glifo == "ds" else "ico")}</span>'
            f'<span class="quem"><span class="nome">{_x(nome)}</span>{sub}</span>'
            + barras_do_sinal(a.get("forca"))
            + f'<button class="btn" data-gesto="{gesto}" data-alvo="{_x(a["id"])}">{verbo}'
            "</button></div>")


def html_dos_achados(perto: list[dict[str, Any]]) -> str:
    saida = []
    for grupo, rotulo, _tipos in GRUPOS_DO_PAREAR:
        do_grupo = [a for a in perto if desenho_do_achado(a)[2] == grupo]
        if do_grupo:
            saida.append(f'<div class="grupo" data-grupo="{grupo}" data-alvo="grupo-{grupo}">'
                         f'<span class="grupo-rot">{rotulo}<i>{len(do_grupo)}</i></span>'
                         + "".join(_html_do_achado(a) for a in do_grupo) + "</div>")
    return "".join(saida)


DICA_DO_PROCURAR = "Procura aparelhos no adaptador aberto. Desligue para parar."


def interruptor_procurar(procurando: object) -> str:
    ligada = " ligada" if procurando == PROCURAR_LIGADO else ""
    return (f'<button class="cadeado{ligada}" data-gesto="radio-procurar" '
            'data-campo="radio-procurando" data-hef-alvo="classe" data-hef-classe="ligada" '
            f'data-hef-quando="{PROCURAR_LIGADO}" data-dica="{DICA_DO_PROCURAR}">'
            '<span class="p"></span>Procurar</button>')


def _molde_do_conectar(cena: dict[str, Any], chips: str = "", achados: str = "") -> str:
    resposta = cena.get("acordar") or {}
    frase = str(resposta.get("frase") or "")
    if frase:
        achados += f'<div class="sala-vazia">{_x(frase)}</div>'
    procurando = any(lug.get("conectando") for lug in cena.get("lugares") or ())
    segurar = (ESPERA_DA_BUSCA.format(desenho=_silhueta({})) if procurando else "".join(
        _o_que_segurar(ap) for ap in cena.get("aparelhos") or () if ap.get("esperando")))
    titulo = (' data-titulo="Procurando" data-pulso="1"' if procurando
              else ' data-titulo="Conectar" data-pulso="1"' if resposta.get("pulso") or segurar
              else ' data-titulo="Conectar"')
    return (f'<template class="painel-molde" data-painel="conectar" data-alvo=""{titulo}>'
            f'<div class="conectar"><div class="botoes-da-procura"><div class="escolha-lugar" role="group" '
            f'aria-label="Em qual adaptador conectar">{chips}</div>'
            f'<div class="procura">{interruptor_procurar(cena.get("procurando"))}{segurar}</div></div>'
            f'<div class="achados">{achados}</div></div></template>')


NENHUM_ADAPTADOR = "Nenhum adaptador Bluetooth encontrado."
BLUETOOTH_NAO_LIGOU = "O Bluetooth não ligou."
PRAZO_DOS_ADAPTADORES_S = 6.0
_O_ACORDAR: dict[str, Any] = {"falhou": False, "ligou_em": None}
_O_DESTINO_CHEGOU = threading.Event()


def html_da_sala(cena: dict[str, Any], com_hz: bool = False) -> str:
    if not cena.get("lugares"):
        if not cena.get("lido", True):
            return str(_monta().NADA_A_DIZER)
        return f'<div class="sala-vazia">{NENHUM_ADAPTADOR}</div>'
    return "".join(html_do_lugar(lug, cena, com_hz) for lug in cena["lugares"])


def html_dos_moldes(cena: dict[str, Any]) -> str:
    if not cena.get("lugares"):
        return _molde_do_conectar(cena) if cena.get("acordar") else ""
    perguntas = "" if _ocupado(cena) else _moldes_de_pergunta(cena)
    return perguntas + _moldes_de_esquecer(cena) + _moldes_de_painel(cena) + _molde_do_balao(cena)


def _molde_do_balao(cena: dict[str, Any]) -> str:
    proposta = cena.get("proposta") or {}
    ap = next((a for a in cena.get("aparelhos", ()) if a["id"] == proposta.get("controle")), None)
    destino = next((lug for lug in cena.get("lugares", ())
                    if lug["id"] == proposta.get("destino") and lug.get("sabido", True)), None)
    if ap is None or destino is None or _ocupado(cena):
        return ""
    desenho = _silhueta(ap) if ap.get("tipo") == "controle" else ""
    pelo_sinal = ' data-pelo-sinal="sim"' if proposta.get("pelo_sinal") else ""
    return (f'<template class="balao-molde" data-controle="{_x(ap["id"])}" '
            f'data-destino="{_x(destino["id"])}"><div class="balao" '
            f'data-destino="{_x(destino["id"])}"{pelo_sinal}>{_ic("lampada")}{desenho}'
            f'<span>{_maiuscula(como_se_chama(ap))} funciona melhor '
            f'n{como_se_chama_o_lugar(destino)}</span>'
            f'<button class="ok" data-gesto="aceitar-sugestao" data-alvo="{_x(ap["id"])}">'
            'Mover</button></div></template>')


GLIFO_SEM_NOME = "ajuda"
CORES_DOS_ADAPTADORES = ("cyan", "purple", "pink", "yellow")
COR_DO_QUINTO_EM_DIANTE = "comment"
NOME_DO_WIFI = "Wi-Fi"
OUTRAS_CONEXOES = "Outras conexões"
COR_DAS_OUTRAS_CONEXOES = "orange"


def cor_do_adaptador(cena: dict[str, Any], lid: str) -> str:
    ids = [str(lug["id"]) for lug in cena.get("lugares") or ()]
    posicao = ids.index(str(lid)) if str(lid) in ids else len(ids)
    return (CORES_DOS_ADAPTADORES[posicao] if posicao < len(CORES_DOS_ADAPTADORES)
            else COR_DO_QUINTO_EM_DIANTE)


def nome_do_grupo(viz: dict[str, Any]) -> tuple[str, str, str]:
    tipo = str(viz.get("tipo") or "")
    sugestao = str(viz.get("sugestao") or "")
    if tipo:
        return (str(viz.get("nome") or dict(TIPOS_DE_RADIO).get(tipo)
                    or _maiuscula(tipo.replace("_", " "))), "do_usuario", glifo_do_tipo(tipo))
    glifo = glifo_do_tipo(viz.get("sugestao_tipo"))
    if sugestao and sugestao == str(viz.get("lido") or ""):
        return _maiuscula(sugestao), "lido", glifo
    if sugestao:
        return f"{_maiuscula(sugestao)}?", "equivale", glifo
    if viz.get("produto"):
        return str(viz["produto"]), "produto", GLIFO_SEM_NOME
    return ESPECIE_DESCONHECIDA, "ninguem", GLIFO_SEM_NOME


def _faixa_da_rede(rede: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    conta = faixa_do_wifi.faixa_no_bluetooth(faixa_do_wifi.RedeSemFio(
        no=str(rede.get("no") or ""), frequencia_mhz=int(rede["mhz"]),
        largura_mhz=rede.get("largura")))
    return {"ini": conta.ini, "fim": conta.fim, "como": conta.como}, conta.largura_informada


TIPOS_COM_COR_NA_REGUA = frozenset({
    "celular", "relogio", TIPO_ACESSORIO, "fone", "caixa", "teclado", "mouse", "wifi", "ruido"})
LEGENDA_DAS_FAIXAS = (
    ("controle", "Controles"), ("celular", "Celular"), ("relogio", "Relógio"),
    (TIPO_ACESSORIO, CATEGORIA_ACESSORIO["legenda"]),
    ("wifi", "Wi-Fi"), ("teclado", "Teclado"), ("mouse", "Mouse"), ("ruido", "Ruído"))
LEGENDA_DE_OUTRO_TIPO = {"gamepad": "controle", "fone": TIPO_ACESSORIO, "caixa": TIPO_ACESSORIO}


def tipo_na_legenda(tipo: str) -> str:
    pilula = LEGENDA_DE_OUTRO_TIPO.get(tipo, tipo)
    return pilula if any(pilula == t for t, _rotulo in LEGENDA_DAS_FAIXAS) else ""


def _evitados_do_lugar(cena: dict[str, Any], lid: str) -> frozenset[int] | None:
    faixas = [v for v in cena.get("evitados", ()) if v.get("lugar") == lid]
    if not faixas and not cena.get("canais_medidos", {}).get(lid, False):
        return None
    return frozenset(c for v in faixas for c in range(int(v["ini"]), int(v["fim"])))


def _a_faixa_do_aparelho(cena: dict[str, Any], lid: str, ap: dict[str, Any]) -> Any:
    lido = _dicionario(_dicionario(cena.get("enlaces")).get(lid)).get(_so_hex(str(ap["id"])))
    lido = _dicionario(lido)
    evitados = lido.get("canais_evitados")
    tipo = str(ap.get("tipo") or "outro")
    nome = (nome_na_conexoes(ap) if tipo == "controle" else str(ap.get("nome") or "")
            ) or nome_do_tipo(tipo)
    return faixas_do_ar.AparelhoNoAdaptador(
        id=str(ap["id"]), tipo=tipo, nome=nome,
        cor=str(ap.get("cor") or "") if tipo == "controle" else "",
        evitados=frozenset(evitados) if isinstance(evitados, list) else None,
        le=bool(lido.get("le")), qualidade_do_enlace=lido.get("qualidade_do_enlace"),
        rssi=lido.get("rssi")
        if lido.get("rssi") is not None else ap.get("sinal"))


def _a_regua_dos_adaptadores(cena: dict[str, Any], *, so_no_ar: bool = False) -> list[Any]:
    adaptadores = []
    for lug in cena.get("lugares") or ():
        lid = str(lug["id"])
        aparelhos = tuple(_a_faixa_do_aparelho(cena, lid, a) for a in _moradores(cena, lid)
                          if a.get("tipo") not in SO_OCUPA_A_PORTA and _no_ar(a)
                          and not (so_no_ar and a.get("esperando")))
        adaptadores.append(faixas_do_ar.Adaptador(
            id=lid, nome=_titulo_do_lugar(lug) or ADAPTADOR_SEM_NOME,
            cor=cor_do_adaptador(cena, lid),
            evitados=_evitados_do_lugar(cena, lid), aparelhos=aparelhos))
    return adaptadores


def _canal_do_wifi(mhz: int) -> str:
    if mhz < 2500:
        return f"2,4 GHz · canal {14 if mhz == 2484 else (mhz - 2407) // 5}"
    if mhz < 5925:
        return f"5 GHz · canal {(mhz - 5000) // 5}"
    return f"6 GHz · canal {(mhz - 5950) // 5}"


def _usb_da_porta(cena: dict[str, Any], quem: str) -> str:
    return next((str(p.get("usb") or "") for p in cena.get("portas", ()) if p.get("ocupa") == quem),
                "")


def _vizinhos_sem_rede(cena: dict[str, Any]) -> list[dict[str, Any]]:
    vizinhos = list(cena.get("vizinhos") or ())
    das_redes = {str(v["id"]) for r in cena.get("wifi") or ()
                 if (v := _o_vizinho_da_rede(r, vizinhos)) is not None}
    return [v for v in vizinhos if str(v["id"]) not in das_redes]


NOTA_DO_USB_3_NO_2_4 = "USB 3.0 + 2,4 GHz"
DICA_DO_USB_3_NO_2_4 = (
    "USB 3.0 e 2,4 GHz juntos: o link USB 3.0 fica colado na antena e costuma derrubar a "
    "placa. Trocar para 5 GHz ou para uma porta USB 2.0 costuma ajudar.")


def _o_vizinho_da_rede(
    rede: dict[str, Any], vizinhos: list[dict[str, Any]]
) -> dict[str, Any] | None:
    chave = str(rede.get("chave") or "")
    if chave.startswith("usb:"):
        achado = next((v for v in vizinhos if str(v["id"]) == chave[4:]), None)
        if achado is not None:
            return achado
    no = str(rede.get("no") or "")
    return next((v for v in vizinhos if no and str(v.get("no") or "") == no), None)


def _id_da_rede(rede: dict[str, Any], viz: dict[str, Any] | None, i: int) -> str:
    if viz is not None:
        return str(viz["id"])
    chave = re.sub(r"[^0-9a-z]+", "-", str(rede.get("chave") or "").lower()).strip("-")
    return f"wifi-{chave}" if chave and not chave.startswith("if-") else f"wifi-{i}"


def _a_saude_do_wifi(rede: dict[str, Any], usb3: bool) -> tuple[Any, str, str]:
    q = rede.get("quedas")
    selo = None
    if isinstance(q, dict) and int(q.get("n") or 0) > 0:
        contadas = queda_do_wifi.Quedas(n=int(q["n"]), ultima_min=int(q.get("ultima") or 1))
        selo = faixas_do_ar.Selo(queda_do_wifi.nivel(contadas), queda_do_wifi.em_palavras(contadas))
    colado = usb3 and int(rede["mhz"]) < 2500
    return selo, NOTA_DO_USB_3_NO_2_4 if colado else "", DICA_DO_USB_3_NO_2_4 if colado else ""


_DESCOBERTA = receptor_sem_fio.Descoberta()
RELER_A_PORTA_NO_GESTO_S = 2.0
TETO_DA_LEITURA_NO_GESTO_S = 10.0
CONFERENCIAS_S = 1.0
_VISTO_NO_GESTO: dict[str, dict[str, Any]] = {}
_GRAVAR_A_BANDA: Callable[[Any], Any] | None = None


def _evitados_dos_adaptadores(ar: dict[str, Any]) -> dict[str, tuple[int, ...] | None]:
    saida: dict[str, tuple[int, ...] | None] = {}
    for fim, publicado in ar.items():
        lista = publicado.get("canais_evitados") if isinstance(publicado, dict) else None
        saida[nome_do_jogador.mac(fim) or str(fim)] = (
            tuple(int(c) for c in lista) if isinstance(lista, list) else None)
    return saida


def _o_receptor_tirado(vizinhos: list[dict[str, Any]]) -> dict[str, Any] | None:
    d = _DESCOBERTA
    if (not (d.ativa or d.passo == receptor_sem_fio.PASSO_NADA)
            or any(v["id"] == d.chave for v in vizinhos)):
        return None
    return _VISTO_NO_GESTO.get(d.chave)


def _andar_a_descoberta(ar: dict[str, Any], agora: float, presente: bool | None = None) -> None:
    d = _DESCOBERTA
    if not d.ativa:
        return
    d.andar(agora, lambda: _evitados_dos_adaptadores(ar), presente)
    if d.passo == receptor_sem_fio.PASSO_ACHOU and d.banda is not None and not d.guardada:
        d.guardada = True
        if d.chave in _WIFI_NO_GESTO:
            _WIFI_MEDIDO[d.chave] = (_WIFI_NO_GESTO[d.chave][1], d.banda)
        else:
            _guardar_a_banda(d.chave, d.banda)


_WIFI_NO_GESTO: dict[str, tuple[str, int]] = {}
"""O Wi-Fi do passo guiado em curso, pelo id da linha: a chave estável da placa e a frequência
da rede quando o gesto começou."""


def _o_wifi_esta_ligado(chave: str, redes: list[dict[str, Any]] | None) -> bool | None:
    if redes is None:
        return None
    if chave:
        return any(str(r.get("chave") or "") == chave for r in redes)
    return any(int(r.get("mhz") or 0) < 2500 for r in redes)


def _guardar_a_banda(chave: str, banda: tuple[int, int]) -> None:
    declaracao = {"radios": {chave: {"banda": [banda[0], banda[1]],
                                     "banda_em": time.strftime("%Y-%m-%d")}}}
    perfil._com_o_src()
    gravar = _GRAVAR_A_BANDA
    if gravar is None:
        from hefesto_dualsense4unix.integrations.lugar_declarado import declarar_a_mesa

        gravar = declarar_a_mesa
    gravar(declaracao)
    _reler_a_declaracao()


def _banda_declarada(declaracao: Any, chave: str) -> list[int] | None:
    radios = getattr(getattr(declaracao, "mesa", None), "radios", None) or {}
    banda = getattr(radios.get(chave), "banda", None)
    return [int(banda[0]), int(banda[1])] if banda else None


def _passo_da_linha(chave: str) -> str:
    d = _DESCOBERTA
    return d.passo if d.chave == chave else ""


def _o_fim_da_descoberta(chave: str) -> str:
    d = _DESCOBERTA
    if d.chave != chave or d.causa not in receptor_sem_fio.FRASE_DA_CAUSA:
        return ""
    if d.causa in receptor_sem_fio.FALA_DO_PRAZO and chave in _WIFI_NO_GESTO:
        return ""
    return receptor_sem_fio.frase_do_fim(d)


def _o_botao_da_descoberta(linha: Any) -> tuple[str, str]:
    if linha.sem_faixa != faixas_do_ar.NAO_DESCOBERTA:
        return "", ""
    passo = _passo_da_linha(linha.id)
    if passo in (receptor_sem_fio.PASSO_TIRE, receptor_sem_fio.PASSO_PONHA,
                 receptor_sem_fio.PASSO_MEDINDO_SEM, receptor_sem_fio.PASSO_MEDINDO_COM):
        return receptor_sem_fio.FRASE_DO_PASSO[passo], ""
    frase = (
        _o_fim_da_descoberta(linha.id) or FAIXA_NAO_ENCONTRADA
        if passo == receptor_sem_fio.PASSO_NADA else linha.sem_faixa)
    return frase, receptor_sem_fio.BOTAO_DE_COMECAR


STORM_DA_TELA_S = 300.0
"""As quedas -71 de 7 dias e o diário do rádio, que o censo das ondas cruza: a 08 à vista os
relê a cada cinco minutos, em fundo (o log do kernel-watch é de dias, não de segundos)."""
_OUVIDOS_NO_AR = censo_das_ondas.OuvidosNoAr()
_WIFI_MEDIDO: dict[str, tuple[int, tuple[int, int]]] = {}
"""A faixa que o passo guiado mediu para cada Wi-Fi, com a frequência da medida: vale enquanto
a rede segue na mesma frequência, e só nesta janela (o canal da rede muda sem aviso; nada vai
ao disco)."""


class _OBluezDaTela:

    def __init__(self, aparelhos: Any) -> None:
        self._aparelhos = tuple(aparelhos or ())

    def aparelhos(self, *, adaptador: str | None = None) -> tuple[Any, ...]:
        return self._aparelhos


def _redes_da_cena(cena: dict[str, Any]) -> list[Any]:
    return [faixa_do_wifi.RedeSemFio(no=str(r.get("no") or ""), frequencia_mhz=int(r["mhz"]),
                                     largura_mhz=r.get("largura"), chave=str(r.get("chave") or ""))
            for r in cena.get("wifi") or () if r.get("mhz")]


def _enlaces_da_cena(cena: dict[str, Any]) -> dict[str, dict[str, Any]]:
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations.ar_do_adaptador import EnlaceLido

    saida: dict[str, dict[str, Any]] = {str(lug["id"]): {} for lug in cena.get("lugares") or ()}
    for lid, lidos in _dicionario(cena.get("enlaces")).items():
        por_endereco = {}
        for endereco, cru in _dicionario(lidos).items():
            e = _dicionario(cru)
            mapa = e.get("canais_evitados")
            por_endereco[str(endereco)] = EnlaceLido(
                bool(e.get("le")), tuple(int(c) for c in mapa) if isinstance(mapa, list) else None,
                e.get("qualidade_do_enlace"))
        saida[str(lid)] = por_endereco
    return saida


def contar_as_ondas(cena: dict[str, Any], *, bluez: Any = None, ouvidos: Any = None,
                    agora: float = 0.0) -> tuple[censo_das_ondas.OndaNoAr, ...]:
    portas = {str(p.get("ocupa")): str(p.get("caminho") or "") for p in cena.get("portas") or ()
              if p.get("ocupa") and p.get("caminho")}
    lugares = {str(lug["id"]) for lug in cena.get("lugares") or ()}
    return censo_das_ondas.censo_das_ondas(
        redes=_redes_da_cena(cena),
        vizinhos=[v for v in cena.get("vizinhos") or () if not _nao_e_sem_fio(v)],
        enlaces=_enlaces_da_cena(cena), bluez=bluez, ouvidos=ouvidos,
        governador=_dicionario(cena.get("governador")),
        hz_de_entrada={str(a["id"]): a.get("hz_mov") for a in cena.get("aparelhos") or ()
                       if a.get("tipo") == "controle"},
        porta_do_adaptador={lid: porta for lid, porta in portas.items() if lid in lugares},
        storm=cena.get("storm"), diario=cena.get("diario_do_radio"), agora=agora,
        nome_do_aparelho=lambda _ap: "")


def ondas_da_cena(cena: dict[str, Any]) -> tuple[censo_das_ondas.OndaNoAr, ...]:
    prontas = cena.get("ondas")
    return tuple(prontas) if prontas is not None else contar_as_ondas(cena)


def _no_2_4(rede: dict[str, Any]) -> bool:
    return int(rede.get("mhz") or 0) < 2500


def _o_wifi_da_cena(cena: dict[str, Any]) -> list[tuple[str, dict[str, Any], Any]]:
    vizinhos = list(cena.get("vizinhos") or ())
    redes = [r for r in cena.get("wifi") or () if r.get("mhz")]
    ondas = [o for o in ondas_da_cena(cena)
             if o.tipo == "wifi" and o.ligacao == censo_das_ondas.LIGACAO_EM_USO]
    return [(_id_da_rede(rede, _o_vizinho_da_rede(rede, vizinhos), i), rede,
             ondas[i] if i < len(ondas) else None) for i, rede in enumerate(redes)]


def _medida_do_wifi(quem: str, rede: dict[str, Any]) -> tuple[int, int] | None:
    medida = _WIFI_MEDIDO.get(quem)
    return medida[1] if medida is not None and medida[0] == int(rede["mhz"]) else None


def _banda_do_wifi(quem: str, rede: dict[str, Any], onda: Any) -> frozenset[int]:
    medida = _medida_do_wifi(quem, rede)
    if medida is not None:
        return faixas_do_ar.banda_do_intervalo(*medida)
    if onda is not None and onda.canais:
        return frozenset(onda.canais)
    faixa, _informada = _faixa_da_rede(rede)
    if faixa["como"] != faixa_do_wifi.PROVAVEL:
        return frozenset()
    return faixas_do_ar.banda_do_intervalo(faixa["ini"], faixa["fim"])


def _como_do_wifi(quem: str, rede: dict[str, Any], onda: Any) -> str:
    if _medida_do_wifi(quem, rede) is not None:
        return censo_das_ondas.COMO_MEDIDO
    return onda.como if onda is not None else censo_das_ondas.COMO_ESTIMADO


def _wifi_que_se_mede(cena: dict[str, Any]) -> set[str]:
    if not _ha_controle_no_radio(cena):
        return set()
    return {quem for quem, rede, onda in _o_wifi_da_cena(cena)
            if _no_2_4(rede) and _banda_do_wifi(quem, rede, onda)
            and _como_do_wifi(quem, rede, onda) == censo_das_ondas.COMO_ESTIMADO}


def _os_outros_radios(cena: dict[str, Any]) -> list[tuple[Any, str]]:
    vizinhos = list(cena.get("vizinhos") or ())
    saida: list[tuple[Any, str]] = []
    da_rede: set[str] = set()
    tirado = cena.get("descobrindo_ausente")
    no_radio = _ha_controle_no_radio(cena)
    for quem, rede, onda in _o_wifi_da_cena(cena):
        if _o_vizinho_da_rede(rede, vizinhos) is not None:
            da_rede.add(quem)
        usb3 = _usb_da_porta(cena, quem) == "3.0"
        sub = _canal_do_wifi(int(rede["mhz"]))
        selo, nota, dica = _a_saude_do_wifi(rede, usb3)
        if selo is None and not _no_2_4(rede):
            selo = faixas_do_ar.Selo("boa", TUDO_CERTO.lower())
        saida.append((faixas_do_ar.Ocupante(
            id=quem, tipo="wifi", nome=NOME_DO_WIFI, sub=sub,
            banda=(_banda_do_wifi(quem, rede, onda) or None) if _no_2_4(rede) else None,
            selo=selo, nota=nota, dica=dica),
            _rotulo_do_ocupante(NOME_DO_WIFI, "wifi", sub)))
    for viz in [*vizinhos, *([tirado] if tirado else [])]:
        if str(viz["id"]) in da_rede or _nao_e_sem_fio(viz):
            continue
        nome, procedencia, glifo = nome_do_grupo(viz)
        sem_nome = glifo == GLIFO_SEM_NOME
        tipo = _tipo_do_vizinho(viz)
        banda = viz.get("banda")
        receptor = _e_receptor_na_tela(viz)
        sub = ("" if tipo == "wifi" else
               ("Receptor 2,4G · descoberto" if banda else "Receptor 2,4G") if receptor
               else "Rádio 2,4G · descoberto" if sem_nome and banda else "")
        sem_faixa = (faixas_do_ar.SEM_REDE if tipo == "wifi" else
                     faixas_do_ar.NAO_DESCOBERTA
                     if _se_descobre(viz) and (no_radio or _em_descoberta(str(viz["id"])))
                     else faixas_do_ar.NAO_SE_MEDE)
        selo = receptor_sem_fio.selo_da_saude(viz.get("saude"), tipo) if receptor else None
        saida.append((faixas_do_ar.Ocupante(
            id=str(viz["id"]), tipo=tipo, nome=nome, sub=sub,
            banda=(frozenset(range(int(banda[0]), int(banda[1])))
                   if isinstance(banda, (list, tuple)) and len(banda) == 2 else None),
            sem_faixa=sem_faixa,
            selo=faixas_do_ar.Selo(selo[0], selo[1]) if selo else None,
            nota=selo[2] if selo else ""),
            _rotulo_do_vizinho(viz, nome, procedencia, glifo, sub)))
    return saida


def _tipo_do_vizinho(viz: dict[str, Any]) -> str:
    if nome_do_grupo(viz)[2] == "wifi":
        return "wifi"
    tipo = str(viz.get("tipo") or viz.get("sugestao_tipo") or "outro")
    return TIPO_DA_LINHA_PELA_ESCOLHA.get(tipo, tipo)


def _e_receptor_na_tela(viz: dict[str, Any]) -> bool:
    return bool(viz.get("receptor")) or _tipo_do_vizinho(viz) in TIPOS_QUE_SAO_RECEPTOR


def _se_descobre(viz: dict[str, Any]) -> bool:
    if _nao_e_sem_fio(viz) or _tipo_do_vizinho(viz) == "wifi":
        return False
    return _e_receptor_na_tela(viz) or nome_do_grupo(viz)[2] == GLIFO_SEM_NOME


def _em_descoberta(chave: str) -> bool:
    return bool(_DESCOBERTA.ativa) and _DESCOBERTA.chave == chave


NAO_SAO_SEM_FIO = frozenset({"webcam", "caixa_de_som", "caixa"})


def _nao_e_sem_fio(viz: dict[str, Any]) -> bool:
    if str(viz.get("tipo") or viz.get("sugestao_tipo") or "") in NAO_SAO_SEM_FIO:
        return True
    return (not viz.get("tipo") and not viz.get("receptor")
            and str(viz.get("lido") or "") in ESPECIES_SO_DE_CABO)


def _rotulo_do_ocupante(nome: str, tipo: str, sub: str) -> str:
    dica = " · ".join(t for t in (nome, sub) if t)
    return (f'<div class="ar-rot" data-dica="{_x(dica)}" role="img" aria-label="{_x(dica)}">'
            f'{_ic(glifo_do_tipo(tipo))}</div>')


def _rotulo_do_vizinho(viz: dict[str, Any], nome: str, procedencia: str, glifo: str,
                       sub: str = "") -> str:
    dica = (f"{sub} · " if sub else "") + ({
        "do_usuario": f"{nome}: canal que o sistema não diz. Toque para trocar.",
        "lido": f"{nome}, lido pelo computador. Toque para trocar.",
        "equivale": f"{nome} Toque para dizer o que é.",
        "produto": f"{nome}. Toque para dizer o que é.",
    }.get(procedencia, "Rádio sem nome. Toque para dizer o que é."))
    return (f'<div class="ar-rot"><button class="rotulo vizinho" data-dica="{_x(dica)}" '
            f'aria-label="{_x(nome)}" data-gesto="vizinho-o-que-e" data-alvo="{_x(viz["id"])}">'
            f'{_ic(glifo)}</button></div>')


def _cor_na_regua(tipo: str, cor: str = "") -> str:
    if tipo == "controle":
        return cor or "var(--texto-suave)"
    return f"var(--c-{tipo if tipo in TIPOS_COM_COR_NA_REGUA else 'outro'})"


def _a_faixa(abre: str, canais: Iterable[tuple[str, str]], mhz: int = 2402, passo: int = 1,
             por_canal: int = 1) -> str:
    antes, corpo = "", []
    for desenho, dica in canais:
        novo = f' data-dica-do-canal="{_x(dica)}">' if dica != antes else ">"
        corpo.append(desenho.replace(">", novo, 1))
        antes = dica
    return f'<div {abre} role="img" tabindex="0" data-mhz="{mhz},{passo},{por_canal}">{"".join(corpo)}</div>'


def _o_canal_le(c: Any) -> tuple[str, str]:
    anuncio = c.estado == faixas_do_ar.ANUNCIO
    sobre = "anúncio, não medido" if anuncio else "não medido"
    return f'<i class="{"n a" if anuncio else "n"}"></i>', f"Canal LE {{c}} · {{mhz}} MHz · {sobre}"


def _trechos_perdidos(celulas: Any) -> dict[int, tuple[int, int]]:
    trechos: dict[int, tuple[int, int]] = {}
    seguidos: list[Any] = []
    for c in [*celulas, None]:
        if seguidos and (c is None or c.estado != faixas_do_ar.PERDIDO
                         or c.dono != seguidos[-1].dono or c.canal != seguidos[-1].canal + 1):
            trechos.update({s.canal: (seguidos[0].canal, seguidos[-1].canal) for s in seguidos})
            seguidos = []
        if c is not None and c.estado == faixas_do_ar.PERDIDO:
            seguidos.append(c)
    return trechos


def _o_canal(c: Any, cores: dict[str, str], nomes: dict[str, str],
             trecho: tuple[int, int] | None = None) -> tuple[str, str]:
    if c.estado in (faixas_do_ar.NAO_MEDIDO, faixas_do_ar.ANUNCIO):
        return _o_canal_le(c)
    onde = "Canal {c} · {mhz} MHz"
    if c.estado == faixas_do_ar.BOM:
        return '<i class="b"></i>', f"{onde} · bom"
    if c.estado == faixas_do_ar.PERDIDO:
        cor = cores.get(c.dono, "var(--c-ruido)")
        dono = nomes.get(c.dono) or faixas_do_ar.nome_do_ruido(c.dono)
        if faixas_do_ar.e_ruido(c.dono) and not dono.startswith(faixas_do_ar.NOME_DO_RUIDO):
            dono = f"{faixas_do_ar.NOME_DO_RUIDO} que {dono}"
        ini, fim = trecho or (c.canal, c.canal)
        dica = f"{onde} · perdido para {dono}" + (f" (canais {ini} a {fim})" if fim > ini else "")
        explica = faixas_do_ar.explicacao_do_ruido(c.dono)
        dica += f".\n{explica}" if explica else ""
        return (f'<i class="p" data-dono="{_x(c.dono)}">'
                f'<u style="--m:{_x(cor)}"></u></i>', dica)
    if c.estado == faixas_do_ar.OCUPADO:
        marca = (f'<u style="--m:{_x(cores.get(c.marca, "var(--c-ruido)"))}"></u>'
                 if c.marca else "")
        quem = f" · {nomes.get(c.marca, '')} perde aqui" if c.marca else ""
        return f'<i class="b">{marca}</i>', f"{onde} · ocupado aqui{quem}"
    return "<i></i>", f"{onde} · livre para os outros"


TUDO_CERTO = "Tudo certo"
FAIXA_NAO_DESCOBERTA = "Faixa ainda não descoberta · clique para descobrir"
FAIXA_NAO_ENCONTRADA = "Precisa de um aparelho no Bluetooth"
FAIXA_NAO_ACHADA = (
    f"{FAIXA_NAO_ENCONTRADA} · A faixa se mede pelo mapa de canais que o adaptador evita, e esse "
    "mapa só existe com algum aparelho conectado pelo Bluetooth, não só o controle. Clique para "
    "tentar de novo.")
DESCOBRIR_A_FAIXA = "Descobrir a faixa"
LE_NAO_MEDIDO = f"{faixas_do_ar.CANAIS_LE} canais de baixa energia, não medidos"
TENTAR_DE_NOVO_SO = "Tentar de novo"
TENTAR_DE_NOVO = f"{FAIXA_NAO_ENCONTRADA} · {TENTAR_DE_NOVO_SO}"
MEDIR_DE_NOVO = "Clique para medir de novo."
DICA_DO_FIM_DA_DESCOBERTA = {
    receptor_sem_fio.CAUSA_SALTA: (
        "Ele troca de canal o tempo todo, então não tem uma faixa só. " + MEDIR_DE_NOVO),
    receptor_sem_fio.CAUSA_SEM_MUDANCA: (
        f"{receptor_sem_fio.FRASE_DA_CAUSA[receptor_sem_fio.CAUSA_SEM_MUDANCA]}. "
        + MEDIR_DE_NOVO),
    receptor_sem_fio.CAUSA_SEM_MAPA: FAIXA_NAO_ACHADA,
    **{causa: f"{sub} {MEDIR_DE_NOVO}" for causa, (_diz, sub) in receptor_sem_fio.FALA_DO_PRAZO.items()},
}


def _o_ponto(linha: Any) -> str:
    selo = linha.selo
    ruim = selo is not None and selo.nivel != "boa"
    nivel = _x(str(selo.nivel).replace(" ", "-")) if selo is not None else ""
    junta = " " if linha.nota.startswith("em ") else " · "
    dito = (_maiuscula(junta.join(t for t in (selo.texto, linha.nota) if t)) if selo is not None
            else _maiuscula(linha.sem_faixa))
    ja_dito = selo is not None and "tira canais" in selo.texto
    so_o_sinal = selo is not None and selo.nivel == faixas_do_ar.SINAL
    extras = [t for t in (
        f"sinal {linha.rssi} dBm" if isinstance(linha.rssi, int) and not so_o_sinal else "",
        (f"qualidade do enlace {linha.qualidade_do_enlace}/255"
         if isinstance(linha.qualidade_do_enlace, int) else ""),
        f"tira canais de {linha.tira_de}" if linha.tira_de and not ja_dito else "",
        linha.dica) if t]
    dica = " · ".join([TUDO_CERTO if selo is not None and not ruim else dito, *extras])
    fala = " · ".join([dito, *extras])
    classe = nivel if selo is not None else "sem"
    return (f'<span class="ar-selo {classe}" role="img" data-dica="{_x(dica)}" '
            f'aria-label="{_x(fala)}"></span>')


def quem_tira_canais(linha: Any, nomes: dict[str, str], subs: dict[str, str]) -> dict[str, str]:
    perdas: dict[str, int] = {}
    for c in linha.celulas or ():
        if c.estado == faixas_do_ar.PERDIDO:
            perdas[c.dono] = perdas.get(c.dono, 0) + 1
    falas = {}
    for dono, n in perdas.items():
        canal = re.search(r"canal \d+", subs.get(dono, ""))
        quem = " ".join(t for t in (nomes.get(dono) or faixas_do_ar.nome_do_ruido(dono),
                                    canal.group(0) if canal else "") if t)
        falas[dono] = f"{quem[:1].upper()}{quem[1:]} tira {n} {'canal' if n == 1 else 'canais'}"
    return falas


DEGRAUS_DO_RESPIRO_HZ = (1.0, 60.0, 125.0, 250.0)


def nivel_do_respiro(hz: Any) -> int:
    if not isinstance(hz, int | float) or isinstance(hz, bool):
        return 0
    return sum(1 for degrau in DEGRAUS_DO_RESPIRO_HZ if hz >= degrau)


def _respiros_da_cena(cena: dict[str, Any]) -> dict[str, int]:
    return {str(a["id"]): nivel_do_respiro(a.get("hz_mov"))
            for lug in cena.get("lugares") or ()
            for a in _moradores(cena, str(lug["id"]))
            if a.get("tipo") == "controle" and _no_ar(a)}


def _a_linha_do_ar(linha: Any, rot: str, cores: dict[str, str], nomes: dict[str, str],
                   subs: dict[str, str] | None = None, respiro: int = 0,
                   fora_do_2_4: tuple[str, dict[str, Any]] | None = None,
                   usb3: int | None = None) -> str:
    cor = cores[linha.id]
    nada = _passo_da_linha(linha.id) == receptor_sem_fio.PASSO_NADA
    if linha.celulas:
        le = linha.sem_faixa == faixas_do_ar.DIVIDE_O_RADIO
        resumo = (f"{nomes[linha.id]}: {linha.bons} dos {CANAIS_DO_BT} canais bons"
                  if linha.bons is not None
                  else f"{nomes[linha.id]}: {LE_NAO_MEDIDO}" if le
                  else f"{nomes[linha.id]}: faixa ocupada")
        classe = "ar-faixa le" if le else "ar-faixa"
        trechos = _trechos_perdidos(linha.celulas)
        faixa = _a_faixa(f'class="{classe}" aria-label="{_x(resumo)}"',
                         (_o_canal(c, cores, nomes, trechos.get(c.canal)) for c in linha.celulas),
                         passo=2 if le else 1, por_canal=2 if le else 1)
    elif linha.tipo == "wifi" and not linha.sem_faixa and fora_do_2_4 is not None:
        faixa = a_faixa_fora_do_2_4(*fora_do_2_4)
    elif linha.tipo == "wifi" and not linha.sem_faixa:
        fala = f"{nomes[linha.id]} · {linha.sub}" if linha.sub else nomes[linha.id]
        faixa = _a_faixa(f'class="ar-faixa" aria-label="{_x(fala)}"',
                         [("<i></i>", "Canal {c} · {mhz} MHz")] * CANAIS_DO_BT)
    else:
        frase, descobrir = _o_botao_da_descoberta(linha)
        if descobrir:
            causa = _DESCOBERTA.causa if _o_fim_da_descoberta(linha.id) else ""
            dica = DICA_DO_FIM_DA_DESCOBERTA.get(causa, FAIXA_NAO_ACHADA) if nada else (
                FAIXA_NAO_DESCOBERTA)
            rotulo = (
                f"{frase} · {TENTAR_DE_NOVO_SO}" if nada else DESCOBRIR_A_FAIXA)
            faixa = (f'<button class="ar-faixa sem descobrir" type="button" '
                     f'data-gesto="receptor-descobrir" data-alvo="{_x(linha.id)}" '
                     f'data-dica="{_x(dica)}" aria-label="{_x(f"{rotulo} · {nomes[linha.id]}")}">'
                     f'<span>{rotulo}</span></button>')
        else:
            passo = f"<span>{_x(frase)}</span>" if frase else ""
            faixa = (f'<div class="ar-faixa sem" role="img" '
                     f'aria-label="{_x(frase or linha.sem_faixa)}">{passo}</div>')
    donos = " ".join(dict.fromkeys(t for t, _n in linha.quem))
    tira = quem_tira_canais(linha, nomes, subs or {})
    perda = ""
    if usb3 is not None and linha.celulas and linha.bons:
        tira[DONO_USB3] = fala_do_usb3(usb3)
        perda = f";--perda:{min(100, usb3 or MARCA_SEM_COMPARACAO)}%"
    culpados = f" data-tira=\"{_x(json.dumps(tira, ensure_ascii=False))}\"" if tira else ""
    if perda:
        culpados += f' data-usb3="{usb3}"'
    if respiro:
        culpados += f' data-respira="{respiro}"'
    return (f'<div class="ar-linha" data-id="{_x(linha.id)}" data-tipo="{_x(linha.tipo)}" '
            f'data-legenda="{_x(tipo_na_legenda(str(linha.tipo)))}" '
            f'data-briga="{_x(" ".join(linha.briga))}" data-quem="{_x(donos)}"{culpados} '
            f'tabindex="0" role="group" aria-label="{_x(nomes[linha.id])}" '
            f'style="--cor:{_x(cor)}{perda}">{rot}{faixa}'
            f'<div class="ar-estado">{_o_ponto(linha)}</div></div>')


FORA_DO_AR_DO_CONTROLE = "não disputa o ar do controle"
FAIXA_FORA_DO_2_4 = {"5 GHz": (5150, 10), "6 GHz": (5945, 15)}
LARGURAS_DO_WIFI = (20, 40, 80, 160, 320)


def fala_fora_do_2_4(banda: str) -> str:
    return f"Rede em {banda} · {FORA_DO_AR_DO_CONTROLE}"


def o_bloco_da_rede(mhz: int, largura: Any) -> tuple[int, int]:
    largura = largura if largura in LARGURAS_DO_WIFI else 20
    borda = mhz - 10
    base = 5945 if mhz >= 5925 else 5735 if borda >= 5735 else 5170
    ini = base + (borda - base) // largura * largura
    return ini, ini + largura


def a_faixa_fora_do_2_4(banda: str, rede: dict[str, Any]) -> str:
    comeco, passo = FAIXA_FORA_DO_2_4[banda]
    mhz = int(rede["mhz"])
    ini, fim = o_bloco_da_rede(mhz, rede.get("largura"))
    canal = _canal_do_wifi(mhz)
    usa = [de < fim and de + passo > ini
           for de in range(comeco, comeco + CANAIS_DO_BT * passo, passo)]
    da_rede = ('<i class="b"></i>', f"{canal} · {{mhz}} MHz")
    return _a_faixa(f'class="ar-faixa banda" data-banda="{_x(banda)}" aria-label="{_x(canal)}"',
                    [da_rede if u else ("<i></i>", "{mhz} MHz") for u in usa], comeco, passo)


def _banda_da_rede(mhz: int) -> str:
    return "5 GHz" if mhz < 5925 else "6 GHz"


def _glifo_do_aparelho(linha: Any) -> str:
    return (_silhueta({"cor": linha.cor}, "ds") if linha.tipo == "controle"
            else _ic(glifo_do_tipo(linha.tipo)))


def _o_rotulo_do_aparelho(linha: Any) -> str:
    return (f'<div class="ar-rot" data-dica="{_x(linha.nome)}" role="img" '
            f'aria-label="{_x(linha.nome)}">{_glifo_do_aparelho(linha)}</div>')


LINHAS_NUMA_COLUNA = 3


def _em_colunas(linhas: list[str]) -> list[str]:
    if len(linhas) <= LINHAS_NUMA_COLUNA:
        return linhas
    linhas_da_grade = (len(linhas) + 1) // 2
    return [f'<div class="ar-duas" style="grid-template-rows:repeat({linhas_da_grade},auto)">'
            + "".join(linhas) + "</div>"]


def html_dos_canais(cena: dict[str, Any]) -> str:
    if not cena.get("lugares"):
        return ""
    de_fora_do_radio = _os_outros_radios(cena)
    ocupantes = [o for o, _r in de_fora_do_radio]
    rotulos = {o.id: r for o, r in de_fora_do_radio}
    regua = faixas_do_ar.montar(_a_regua_dos_adaptadores(cena), ocupantes)
    quem_disputa = faixas_do_ar.montar(_a_regua_dos_adaptadores(cena, so_no_ar=True), ocupantes)
    cores, nomes = {faixas_do_ar.RUIDO: "var(--c-ruido)"}, {}
    subs: dict[str, str] = {}
    for _ad, linhas in regua.grupos:
        for linha in linhas:
            cores[linha.id], nomes[linha.id] = _cor_na_regua(linha.tipo, linha.cor), linha.nome
    for linha in regua.outros:
        cores[linha.id], nomes[linha.id] = _cor_na_regua(linha.tipo), linha.nome
        subs[linha.id] = linha.sub
    saida = []
    respiros = _respiros_da_cena(cena)
    perdas = perdas_para_o_usb3(cena, adaptadores_ao_lado_do_usb3())
    pede = {str(x.get("lugar")) for x in cena.get("pedindo") or ()}
    pulso = (f'<span class="ar-pulso" role="img" data-dica="{PEDINDO_PARA_PAREAR}" '
             f'aria-label="{PEDINDO_PARA_PAREAR}"></span>')
    for ad, linhas in regua.grupos:
        if not linhas and ad.id not in pede:
            continue
        saida.append(f'<div class="ar-bloco"><div class="ar-grupo cor-{_x(ad.cor)}" data-grupo="{_x(ad.id)}">'
                     f'{_ic("radio", "glifo-do-grupo")}<b>{_x(ad.nome)}</b>'
                     f'{pulso if ad.id in pede else ""}</div>')
        if linhas:
            saida += [f'<div class="ar-do cor-{_x(ad.cor)}" data-do="{_x(ad.id)}">' + "".join(_em_colunas(
                [_a_linha_do_ar(ln, _o_rotulo_do_aparelho(ln), cores, nomes, subs,
                                respiros.get(ln.id, 0), usb3=perdas.get(ln.id))
                 for ln in linhas]))
                + "</div>"]
        saida.append("</div>")
    de_fora = html_das_ondas_de_fora(cena, quem_disputa, rotulos, cores, nomes)
    if de_fora:
        saida.append(de_fora)
    return '<div class="ar">' + "".join(saida) + "</div>"


MEDIR_O_WIFI = "Medir o Wi-Fi"
POR_PERTO = "Por perto"
OUVIDOS_NO_AR = "Ouvidos no ar"
NAO_SE_SABE = "Não se sabe"
COMO_SE_SABE = {censo_das_ondas.COMO_ESTIMADO: "Estimado", censo_das_ondas.COMO_MEDIDO: "Medido",
                censo_das_ondas.COMO_DESCOBERTO: "Descoberto",
                censo_das_ondas.COMO_PELO_PADRAO: "Pelo padrão",
                censo_das_ondas.COMO_ANUNCIADO: "Anunciado"}


def _plural_de(n: int, um: str, muitos: str) -> str:
    return f"{n} {um if n == 1 else muitos}"


def _quem_perde_para(dono: str, regua: Any) -> list[Any]:
    perdas = []
    for _ad, linhas in regua.grupos:
        for linha in linhas:
            n = sum(1 for c in linha.celulas
                    if c.estado == faixas_do_ar.PERDIDO and c.dono == dono)
            if n:
                perdas.append((linha, n))
    return [linha for linha, _n in sorted(perdas, key=lambda x: -x[1])]


def _fala_das_quedas(quedas: censo_das_ondas.QuedasDaPorta | None) -> str:
    if quedas is None or not quedas.na_porta:
        return ""
    partes = [_plural_de(quedas.na_porta, "queda", "quedas") + " da porta em 7 dias"]
    if quedas.logo_depois_do_71:
        partes.append(_plural_de(quedas.logo_depois_do_71, "ponte caiu", "pontes caíram")
                      + " logo depois")
    return " · ".join(partes)


def _lista_dos_que_perdem(linhas: list[Any]) -> str:
    itens = "".join(
        f'<li>{_glifo_do_aparelho(linha)}<span class="nm">{_x(linha.nome)}</span></li>'
        for linha in linhas)
    return f"<ul>{itens}</ul>" if itens else ""


def _o_detalhe(titulo: str, sub: str, corpo: str, glifo: str = "") -> str:
    dito = f"<span>{_x(sub)}</span>" if sub else ""
    return (f'<div class="onda-detalhe" role="tooltip"><p class="od-tit">{glifo}'
            f"<b>{_x(titulo)}</b>{dito}</p>{corpo}</div>")


def _selo_de_fora(linha: Any, rotulo: str, regua: Any, cores: dict[str, str],
                  nomes: dict[str, str], onda: Any, como: str, medir: bool,
                  fora_do_2_4: tuple[str, dict[str, Any]] | None = None) -> str:
    wifi = linha.tipo == "wifi"
    glifo = _ic("wifi") if wifi else _glifo_do_aparelho(linha)
    sub = " · ".join(t for t in ((linha.sub if wifi else ""), COMO_SE_SABE.get(como, "")) if t)
    quedas = _fala_das_quedas(getattr(onda, "quedas", None))
    corpo = ((f'<p class="od-banda">{_x(fala_fora_do_2_4(fora_do_2_4[0]))}</p>'
                if fora_do_2_4 is not None else "")
             + _lista_dos_que_perdem(_quem_perde_para(linha.id, regua))
             + (f'<p class="od-quedas">{_x(quedas)}</p>' if quedas else "")
             + (f'<button class="btn od-medir" data-gesto="receptor-descobrir" '
                f'data-alvo="{_x(linha.id)}">{_ic("wifi")} {MEDIR_O_WIFI}</button>'
                if medir else ""))
    rot = (rotulo.replace('<div class="ar-rot"', f'<div class="ar-rot onda" data-fonte="{_x(linha.id)}"', 1)
           .removesuffix("</div>") + _o_detalhe(linha.nome, sub, corpo, glifo) + "</div>")
    return _a_linha_do_ar(linha, rot, cores, nomes, fora_do_2_4=fora_do_2_4)


def _selo_dos_de_perto(ondas: list[Any]) -> str:
    glifos, itens = [], []
    for o in ondas:
        glifo, dito, _grupo = desenho_do_achado({"desenho": o.desenho or o.tipo})
        glifos.append(_ic(glifo))
        canais = (NAO_SE_SABE if o.canais is None
                  else _plural_de(len(faixas_do_ar.CANAIS_DE_ANUNCIO_LE), "canal de anúncio",
                                  "canais de anúncio"))
        itens.append(f'<li>{_ic(glifo)}<span class="nm">{_x(dito)}</span>'
                     f'<span class="v">{_x(canais)}</span></li>')
    detalhe = _o_detalhe(POR_PERTO, OUVIDOS_NO_AR, f"<ul>{''.join(itens)}</ul>")
    return (f'<div class="onda perto" tabindex="0" data-fonte="perto" role="img" '
            f'aria-label="{len(ondas)} {POR_PERTO.lower()}">{"".join(glifos)}{detalhe}</div>')


def html_das_ondas_de_fora(cena: dict[str, Any], regua: Any, rotulos: dict[str, str],
                           cores: dict[str, str], nomes: dict[str, str]) -> str:
    wifi = {quem: (rede, onda) for quem, rede, onda in _o_wifi_da_cena(cena)}
    ondas = ondas_da_cena(cena)
    por_chave = {o.chave: o for o in ondas if o.chave}
    medir = _wifi_que_se_mede(cena)
    linhas = []
    for linha in regua.outros:
        rede, onda = wifi.get(linha.id, (None, por_chave.get(linha.id)))
        como = ((_como_do_wifi(linha.id, rede, onda) if _no_2_4(rede) else "")
                if rede is not None else getattr(onda, "como", ""))
        fora = (None if rede is None or _no_2_4(rede)
                else (_banda_da_rede(int(rede["mhz"])), rede))
        linhas.append(_selo_de_fora(linha, rotulos[linha.id], regua, cores, nomes, onda, como,
                                    linha.id in medir, fora))
    perto = [o for o in ondas if o.ligacao == censo_das_ondas.LIGACAO_OUVIDA]
    if perto:
        linhas.append(_selo_dos_de_perto(perto))
    if not linhas:
        return ""
    return (f'<div class="ar-bloco"><div class="ar-grupo cor-{COR_DAS_OUTRAS_CONEXOES}" data-grupo="outras-conexoes">'
            f'{_ic("radio", "glifo-do-grupo")}<b>{OUTRAS_CONEXOES}</b></div>'
            f'<div class="ar-do outros cor-{COR_DAS_OUTRAS_CONEXOES}">{"".join(linhas)}</div></div>')


def faixa_achada(banda: tuple[int, int] | None, tipo: str = "") -> str:
    if not banda:
        return ""
    ini, fim = int(banda[0]), int(banda[1])
    celulas = "".join(f'<i{" class=" + chr(34) + "b" + chr(34) if ini <= c < fim else ""}></i>'
                      for c in range(CANAIS_DO_BT))
    fala = f"Canais {ini} a {fim - 1} · {2402 + ini} a {2402 + fim - 1} MHz"
    return (f'<div class="ar-faixa" role="img" aria-label="{fala}" '
            f'style="--cor:{_x(_cor_na_regua(tipo or "outro"))}">{celulas}</div>'
            f'<p class="df-canais">{fala}</p>')


def _o_tentar_de_novo(chave: str) -> str:
    return (f'<button class="btn df-de-novo" data-gesto="receptor-descobrir" '
            f'data-alvo="{_x(chave)}">{TENTAR_DE_NOVO_SO}</button>')


def campos_da_descoberta(cena: dict[str, Any]) -> dict[str, str]:
    d = _DESCOBERTA
    viz = next((v for v in [*(cena.get("vizinhos") or ()), cena.get("descobrindo_ausente") or {}]
                if v and str(v.get("id")) == d.chave), None)
    nome, _procedencia, _glifo = nome_do_grupo(viz) if viz else ("", "", "")
    tipo = str((viz or {}).get("tipo") or (viz or {}).get("sugestao_tipo") or "")
    de = "receptor"
    if d.chave and d.chave in _WIFI_NO_GESTO:
        de, tipo = "wifi", "wifi"
        mhz = _WIFI_NO_GESTO[d.chave][1]
        nome = _canal_do_wifi(mhz) if mhz else NOME_DO_WIFI
    fim = ""
    prazo = d.passo == receptor_sem_fio.PASSO_NADA and d.causa in receptor_sem_fio.FALA_DO_PRAZO
    if d.passo == receptor_sem_fio.PASSO_ACHOU:
        fim = faixa_achada(d.banda, tipo)
    elif d.passo == receptor_sem_fio.PASSO_NADA and not prazo:
        fim = f'<p class="df-canais">{_x(receptor_sem_fio.frase_do_fim(d))}</p>'
    longa = d.longa and d.passo == receptor_sem_fio.PASSO_PONHA and de == "receptor"
    return {"descoberta-passo": d.passo if d.chave else "", "descoberta-quem": nome,
            "descoberta-de-novo": _o_tentar_de_novo(d.chave) if _ha_controle_no_radio(cena) else "",
            "descoberta-fim": fim, "descoberta-de": de,
            "descoberta-longa": "sim" if longa else "",
            "descoberta-causa": d.causa if prazo and de == "receptor" else ""}


TRILHA_DO_WIFI = (
    (receptor_sem_fio.PASSO_TIRE, "Desligue"), (receptor_sem_fio.PASSO_MEDINDO_SEM, "Mede sem ele"),
    (receptor_sem_fio.PASSO_PONHA, "Ligue de novo"),
    (receptor_sem_fio.PASSO_MEDINDO_COM, "Mede com ele"))
FALA_DO_WIFI = {
    receptor_sem_fio.PASSO_TIRE: ("Desligue o Wi-Fi",
                                  "Pelo menu da rede. O Hefesto percebe sozinho."),
    receptor_sem_fio.PASSO_MEDINDO_SEM: ("Medindo sem ele",
                                         "Deixe o Wi-Fi desligado por alguns segundos."),
    receptor_sem_fio.PASSO_PONHA: ("Ligue o Wi-Fi de novo", "A internet volta em seguida."),
    receptor_sem_fio.PASSO_MEDINDO_COM: ("Medindo com ele", "Abra um vídeo enquanto mede."),
    receptor_sem_fio.PASSO_ACHOU: ("Faixa medida", ""),
    receptor_sem_fio.PASSO_NADA: receptor_sem_fio.FALA_DO_PASSO[receptor_sem_fio.PASSO_NADA],
}
"""O passo guiado do Wi-Fi (o desenho de 08/12/2026): o mesmo fluxo do «Descobrir a faixa», com
desligar e ligar o Wi-Fi no lugar de tirar e pôr o receptor."""


def html_da_descoberta(campos: dict[str, str], giro: str) -> str:
    do_wifi_no_passo = dict(TRILHA_DO_WIFI)
    trilha = ('<div class="df-trilha">' + "".join(
        f'<span class="df-passo" data-passo="{chave}"><i class="n">{n}</i>'
        f'<span class="receptor">{_x(rotulo)}</span>'
        f'<span class="wifi">{_x(do_wifi_no_passo[chave])}</span></span>'
        for n, (chave, rotulo) in enumerate(receptor_sem_fio.TRILHA_DOS_PASSOS, 1)) + "</div>")

    def falas(por_passo: Any, de: str) -> str:
        return "".join(
            f'<div class="df-fala {de}" data-passo="{chave}"><p class="df-diz">{_x(diz)}</p>'
            + (f'<p class="df-sub">{_x(sub)}</p>' if sub else "") + "</div>"
            for chave, (diz, sub) in por_passo.items())

    gesto = ('<svg class="df-gesto receptor" viewBox="0 0 120 80" aria-hidden="true">'
             '<rect class="df-porta" x="8" y="26" width="34" height="28" rx="4"/>'
             '<rect class="df-furo" x="24" y="33" width="18" height="14" rx="1.5"/>'
             '<g class="df-receptor"><rect x="46" y="31" width="20" height="18" rx="2"/>'
             '<rect x="66" y="27" width="30" height="26" rx="5"/></g>'
             '<path class="df-seta" d="M70 68h30m-8-6 8 6-8 6"/></svg>')
    do_wifi = ('<svg class="df-gesto wifi" viewBox="0 0 120 80" aria-hidden="true">'
               '<rect class="df-porta" x="10" y="28" width="56" height="26" rx="13"/>'
               '<g class="df-chave"><circle cx="24" cy="41" r="9"/></g>'
               '<path d="M84 46a6 6 0 0 1 12 0M78 40a14 14 0 0 1 24 0M72 34a22 22 0 0 1 36 0"/>'
               '<circle cx="90" cy="52" r="2.5"/></svg>')
    de = campos.get("descoberta-de") or "receptor"
    so_do_receptor = {"espera-longa": receptor_sem_fio.FALA_DA_ESPERA_LONGA,
                      **{f"prazo-{causa}": fala
                         for causa, fala in receptor_sem_fio.FALA_DO_PRAZO.items()}}
    return (
        '<div class="tela-nova df-janela" id="descobrir-a-faixa"><div class="tn-cx df-cx" '
        'data-campo="descoberta-passo" data-hef-alvo="atributo" data-hef-atributo="data-passo" '
        f'data-passo="{_x(campos["descoberta-passo"])}">'
        '<i hidden class="df-de" data-campo="descoberta-de" data-hef-alvo="atributo" '
        f'data-hef-atributo="data-de" data-de="{_x(de)}"></i>'
        '<i hidden class="df-espera" data-campo="descoberta-longa" data-hef-alvo="atributo" '
        f'data-hef-atributo="data-longa" data-longa="{_x(campos.get("descoberta-longa", ""))}"></i>'
        '<i hidden class="df-causa" data-campo="descoberta-causa" data-hef-alvo="atributo" '
        f'data-hef-atributo="data-causa" data-causa="{_x(campos.get("descoberta-causa", ""))}"></i>'
        f'<div class="tn-topo"><span class="tn-tit"><span class="receptor">{DESCOBRIR_A_FAIXA}'
        f'</span><span class="wifi">{MEDIR_O_WIFI}</span></span>'
        f'<span class="df-quem" data-campo="descoberta-quem">{_x(campos["descoberta-quem"])}</span>'
        '<a class="tn-x" href="#" data-gesto="receptor-cancelar" data-dica="Fechar">\u00d7</a>'
        "</div>"
        + trilha
        + f'<div class="tn-corpo df-corpo"><div class="df-cena">{gesto}{do_wifi}'
        f'<span class="df-giro" role="img" aria-label="Medindo" style="--giro:{_x(giro)}"></span></div>'
        f'<div class="df-falas">{falas(receptor_sem_fio.FALA_DO_PASSO, "receptor")}'
        f'{falas(so_do_receptor, "receptor")}{falas(FALA_DO_WIFI, "wifi")}'
        '<div class="df-fim" data-campo="descoberta-fim" data-hef-alvo="html">'
        f'{campos["descoberta-fim"]}</div></div></div>'
        '<div class="tn-rod"><a class="btn df-parar" href="#" data-gesto="receptor-cancelar">'
        'Cancelar</a><span style="display:contents" data-campo="descoberta-de-novo" '
        f'data-hef-alvo="html">{campos["descoberta-de-novo"]}</span>'
        '<a class="btn principal df-pronto" href="#" data-gesto="receptor-cancelar">Pronto</a>'
        '</div></div></div>')


_SALA_NA_TELA: dict[str, str] = {}


def _sem_o_que_pisca(cena: dict[str, Any]) -> dict[str, Any]:
    return {**cena, "ocupado": False, "niveis": {}, "dicas": {},
            "lugares": [{**lug, "varrendo": False, "conectando": False}
                        for lug in cena.get("lugares") or ()]}


def _sala_estavel(cena: dict[str, Any]) -> str:
    chave = html_da_sala(_sem_o_que_pisca(cena))
    if _SALA_NA_TELA.get("chave") != chave:
        _SALA_NA_TELA.update(chave=chave, html=html_da_sala(cena))
    return _SALA_NA_TELA["html"]


_NIVEL_NA_TELA: dict[str, tuple[str, float]] = {}
_RELOGIO_DO_NIVEL: Callable[[], float] = time.monotonic
_ORDEM_DO_NIVEL = {"": -1, NIVEL_ENGASGA: 0, NIVEL_MEDIO: 1, NIVEL_LISO: 2}


def _nivel_seguro(uniq: str, nivel: str, agora: float) -> str:
    antes = _NIVEL_NA_TELA.get(uniq)
    if (antes is None or not nivel or not antes[0]
            or _ORDEM_DO_NIVEL[nivel] <= _ORDEM_DO_NIVEL[antes[0]]
            or agora - antes[1] >= SEGURA_O_NIVEL_S):
        _NIVEL_NA_TELA[uniq] = (nivel, agora)
        return nivel
    return antes[0]


_REFERENCIA_DO_HZ: dict[tuple[str, str], tuple[int, float, float]] = {}
_CAUSA_NA_TELA: dict[str, tuple[str, str]] = {}


def _diagnostico_do_controle(a: dict[str, Any], controles: list[dict[str, Any]],
                             cena: dict[str, Any], segurar: bool, agora: float) -> Diagnostico:
    lugar = str(a.get("lugar") or "")
    uid = str(a["id"])
    referencia = a.get("hz_referencia")
    if referencia is None and segurar and a.get("hz_mov") is not None:
        dividem = sum(1 for o in controles if str(o.get("lugar") or "") == lugar
                      and not o.get("usb"))
        chave = (uid, lugar)
        for outra in [k for k in _REFERENCIA_DO_HZ if k[0] == uid and k != chave]:
            del _REFERENCIA_DO_HZ[outra]
        _REFERENCIA_DO_HZ[chave] = atualizar_a_referencia(
            _REFERENCIA_DO_HZ.get(chave), dividem, a["hz_mov"], agora)
        referencia = _REFERENCIA_DO_HZ[chave][1]
    return diagnosticar_o_movimento(
        a.get("hz_mov"), sinal_dbm=a.get("sinal"), referencia_hz=referencia,
        via_radio=not a.get("usb"),
        adaptador_cheio=not _a_conta_fecha(cena, lugar))


def _niveis_e_dicas(controles: list[dict[str, Any]], cena: dict[str, Any], segurar: bool,
                    agora: float) -> tuple[list[str], list[str]]:
    niveis: list[str] = []
    dicas: list[str] = []
    for a in controles:
        uid = str(a["id"])
        d = _diagnostico_do_controle(a, controles, cena, segurar, agora)
        nivel, causa = d.nivel, d.causa
        if segurar:
            nivel = _nivel_seguro(uid, d.nivel, agora)
            if nivel == d.nivel:
                _CAUSA_NA_TELA[uid] = (nivel, d.causa)
            else:
                causa = _CAUSA_NA_TELA.get(uid, (nivel, ""))[1]
        if a.get("ponte_pausada"):
            causa = CAUSA_LONGE_PAUSADA
        niveis.append(nivel)
        dicas.append(dica_do_movimento(nivel, causa))
    return niveis, dicas


def campos_da_secao(cena: dict[str, Any], *, segurar: bool = False) -> dict[str, Any]:
    controles = [a for lug in cena.get("lugares", ()) for a in _moradores(cena, str(lug["id"]))
                 if a.get("tipo") == "controle" and not a.get("esperando") and _no_ar(a)]
    lugares = list(cena.get("lugares") or ())
    agora = _RELOGIO_DO_NIVEL()
    da_ponte = [(_hz_da_ponte_seguro(a, agora) if segurar else _hz_da_ponte(a))
                if a.get("ponte") in ("som", "haptica") else "" for a in controles]
    niveis, dicas = _niveis_e_dicas(controles, cena, segurar, agora)
    if segurar:
        for saiu in set(_NIVEL_NA_TELA) - {str(a["id"]) for a in controles}:
            del _NIVEL_NA_TELA[saiu]
            _CAUSA_NA_TELA.pop(saiu, None)
            for chave in [k for k in _REFERENCIA_DO_HZ if k[0] == saiu]:
                del _REFERENCIA_DO_HZ[chave]
        for saiu in set(_PONTE_CEDEU_EM) - {str(a["id"]) for a in controles}:
            del _PONTE_CEDEU_EM[saiu]
    cena = {**com_a_falta(cena),
            "niveis": {str(a["id"]): n for a, n in zip(controles, niveis, strict=True)},
            "dicas": {str(a["id"]): d for a, d in zip(controles, dicas, strict=True)}}
    return {
        "radio-sala": _sala_estavel(cena),
        "radio-quantos": str(len(lugares)),
        "radio-varrendo": ["sim" if lug.get("varrendo") else "" for lug in lugares],
        "radio-conectando": ["sim" if lug.get("conectando") else "" for lug in lugares],
        "radio-procurando": str(cena.get("procurando") or TRAVESSAO_DO_PROCURAR),
        "radio-moldes": html_dos_moldes(cena),
        "hz-movimento": [_hz(a.get("hz_mov")) for a in controles],
        "hz-nivel": niveis,
        "hz-dica": dicas,
        "hz-giro": [_hz(a.get("hz_mov")) if a.get("giro", True) else "" for a in controles],
        "hz-voz": [_hz(a.get("hz_voz")) if a.get("mic") else "" for a in controles],
        "hz-som": [ponte if a.get("ponte") == "som" else hz_parado(a, "som")
                   for a, ponte in zip(controles, da_ponte, strict=True)],
        "hz-vibra": [ponte if leva_a_vibracao(a) else hz_parado(a, "vibra")
                     for a, ponte in zip(controles, da_ponte, strict=True)],
        "espectro-canais": html_dos_canais(cena),
        "radio-ocupado": "sim" if _ocupado(cena) else "",
        "radio-um-so": "sim" if len(lugares) < 2 else "",
        **campos_da_descoberta(cena),
    }


def _ler_o_wifi() -> list[dict[str, Any]] | None:
    perfil._com_o_src()
    redes = faixa_do_wifi.ler_as_redes()
    if redes is None:
        return None
    return [{"no": r.no, "mhz": r.frequencia_mhz, "largura": r.largura_mhz,
             "chave": r.chave} for r in redes]


def _ler_o_storm() -> Any:
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations import exame_da_mesa

    log = exame_da_mesa.log_do_kernel_watch()
    if log is None:
        return None
    return exame_da_mesa.storm_por_porta(log=log, nomear=exame_da_mesa._sem_nome)


def _ler_o_diario_do_radio() -> list[dict[str, Any]]:
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations import diario_do_radio

    return diario_do_radio.ler(desde=time.time() - 7 * 86400.0)


def _ler_as_quedas() -> dict[str, Any] | None:
    perfil._com_o_src()
    return queda_do_wifi.ler_as_quedas()


def _o_wifi_com_as_quedas(
    redes: list[dict[str, Any]], quedas: dict[str, Any] | None
) -> list[dict[str, Any]]:
    saida = []
    for rede in redes:
        q = (quedas or {}).get(str(rede.get("chave") or ""))
        saida.append({**rede, "quedas": {"n": q.n, "ultima": q.ultima_min}} if q is not None
                     else dict(rede))
    return saida


def _ler_a_maquina() -> tuple[Any, dict[int, str]]:
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations.mesa_de_radio import controladores_dos_barramentos
    from hefesto_dualsense4unix.utils.maquina import carregar_maquina

    return carregar_maquina(), dict(controladores_dos_barramentos())


def _dicionario(valor: object) -> dict[str, Any]:
    return valor if isinstance(valor, dict) else {}


_tipo_pela_aparencia = censo_das_ondas._tipo_pela_aparencia
desenho_do_aparelho = censo_das_ondas.desenho_do_aparelho
_tipo_do_aparelho = censo_das_ondas.tipo_do_aparelho
"""A dedução do tipo e do desenho mora no censo das ondas (o dono único): a janela de parear, a
sala e o censo leem a mesma conta."""


def _tipo_que_o_usuario_disse(endereco: str) -> str:
    do_disco = getattr(_declaracao(), "aparelhos", None)
    dado = do_disco.get(_so_hex(endereco).lower()) if isinstance(do_disco, dict) else None
    tipo = str(getattr(dado, "tipo", "") or "")
    return TIPO_DA_LINHA_PELA_ESCOLHA.get(tipo, tipo)


def _com_a_categoria_do_enlace(aparelhos: list[dict[str, Any]],
                               enlaces: dict[str, dict[str, Any]]) -> None:
    for ap in aparelhos:
        if ap.get("tipo") != "outro" or ap.get("tipo_do_usuario"):
            continue
        do_lugar = _dicionario(enlaces.get(str(ap.get("lugar") or "")))
        if _dicionario(do_lugar.get(_so_hex(str(ap.get("id") or "")))).get("le") is True:
            ap["tipo"] = TIPO_ACESSORIO


def _cor_declarada_de(aparelho: str) -> str:
    try:
        from hefesto_dualsense4unix.integrations.cor_do_plastico import nome_do_aparelho
        from hefesto_dualsense4unix.interface import mesa_viva

        cor = mesa_viva.cor_declarada(_so_hex(aparelho), _declaracao())
        return nome_do_aparelho(cor) if cor is not None and cor.nome else ""
    except Exception:
        return ""


def _quem_pede_para_parear(central: dict[str, Any], lugares: list[dict[str, Any]],
                           aparelhos_bz: tuple[Any, ...]) -> list[dict[str, str]]:
    ids = {str(lug["id"]) for lug in lugares}
    nomes = nome_do_jogador.nomes_dos_aparelhos(aparelhos_bz)
    saida = []
    for x in central.get("pedindo") or ():
        if not isinstance(x, dict):
            continue
        aparelho = nome_do_jogador.mac(x.get("aparelho"))
        lugar = nome_do_jogador.mac(x.get("adaptador"))
        if not aparelho or lugar not in ids:
            continue
        alias = nome_dado(x.get("nome"))
        dado = nomes.get(aparelho) or (alias if e_nome_do_usuario(alias) else "")
        saida.append({"aparelho": aparelho, "lugar": lugar,
                      "nome": dado or nome_sem_dono(_cor_declarada_de(aparelho))})
    return saida


def _modelo_do_radio(radio: Any) -> str:
    vid, pid = str(getattr(radio, "vid", "") or ""), str(getattr(radio, "pid", "") or "")
    return f"{vid}:{pid}" if vid or pid else ""


REDE_DO_WIFI_S = 60.0
"""O Wi-Fi e as quedas não têm sinal barato nesta janela: a 08 à vista os relê a cada minuto."""

_SELO_DA_MAQUINA: list[object] = [None]


def _a_maquina_pelo_selo() -> Any:
    perfil._com_o_src()
    from hefesto_dualsense4unix.utils.maquina import caminho_da_maquina

    try:
        st = os.stat(caminho_da_maquina())
        selo: object = (st.st_mtime_ns, st.st_size, st.st_ino)
    except OSError:
        selo = None
    if selo != _SELO_DA_MAQUINA[0]:
        _SELO_DA_MAQUINA[0] = selo
        em_fundo.esquecer("maquina")
    return em_fundo.em_fundo("maquina", _ler_a_maquina, REDE_DO_WIFI_S)


class _SemMedida:
    @contextlib.contextmanager
    def parte(self, _nome: str) -> Any:
        yield


def _a_medida() -> Any:
    return _MEDIDA_DO_TIQUE.get() or _SemMedida()


def cena_do_radio(ctx: Contexto) -> dict[str, Any]:
    medir = _a_medida()
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations import entrada_a_entrada
    from hefesto_dualsense4unix.utils.maquina import MaquinaConfig, nome_dado_ao_adaptador

    st: dict[str, Any] = ctx.state or {}
    ar: dict[str, Any] = _dicionario(st.get("radio_ar"))
    governador: dict[str, Any] = _dicionario(st.get("radio_governador"))
    central: dict[str, Any] = _dicionario(st.get("radio_central"))
    with medir.parte("bluez"):
        bluez = em_fundo.o_bluez()
    with medir.parte("máquina"):
        lida = _a_maquina_pelo_selo()
    with medir.parte("wifi"):
        redes_lidas = (
            em_fundo.em_fundo("wifi", _ler_o_wifi, RELER_A_PORTA_NO_GESTO_S)
            if _DESCOBERTA.ativa and _DESCOBERTA.chave in _WIFI_NO_GESTO
            else em_fundo.em_fundo("wifi", _ler_o_wifi, REDE_DO_WIFI_S))
        wifi = _o_wifi_com_as_quedas(redes_lidas or [],
                                     em_fundo.em_fundo("wifi-quedas", _ler_as_quedas,
                                                       REDE_DO_WIFI_S))
    maquina, controladores = lida if lida else (None, {})
    with medir.parte("mesa"):
        if _DESCOBERTA.ativa:
            em_fundo.em_fundo("mesa-do-gesto", lambda: _mesa_do_radio(recarregar=True),
                              RELER_A_PORTA_NO_GESTO_S)
        mesa = _mesa_do_radio()
    adaptadores_bz, aparelhos_bz = bluez if bluez else ((), ())

    por_hci = {str(getattr(a, "interface", "")): a for a in getattr(mesa, "adaptadores", ()) or ()}
    enderecos: list[str] = []
    for a in adaptadores_bz:
        if nome_do_jogador.mac(a.endereco) and nome_do_jogador.mac(a.endereco) not in enderecos:
            enderecos.append(nome_do_jogador.mac(a.endereco))
    for chave in (*ar.keys(), *governador.keys()):
        if nome_do_jogador.mac(chave) and nome_do_jogador.mac(chave) not in enderecos:
            enderecos.append(nome_do_jogador.mac(chave))
    bz_de = {nome_do_jogador.mac(a.endereco): a for a in adaptadores_bz}

    agora = time.time()
    movimentos = [m for m in central.get("movimentos") or () if isinstance(m, dict)]
    busca = central.get("busca") if isinstance(central.get("busca"), dict) else None
    if busca and 0 < float(busca.get("ate") or 0) <= agora:
        busca = None
    busca_em = nome_do_jogador.mac(busca.get("adaptador")) if busca else ""
    esperando = [m for m in movimentos if _ainda_espera(m, agora, busca_em)]
    ocupado = any(m.get("aparelho") for m in esperando)

    apertadas = {n for par in getattr(mesa, "apertadas", ()) or () for n in par}

    lugares: list[dict[str, Any]] = []
    evitados: list[dict[str, Any]] = []
    canais_medidos: dict[str, bool] = {}
    enlaces: dict[str, dict[str, Any]] = {}
    portas: list[dict[str, Any]] = []
    for end in enderecos:
        bz = bz_de.get(end)
        mz = por_hci.get(str(getattr(bz, "hci", ""))) if bz is not None else None
        lugar = str(getattr(bz, "lugar", "") or getattr(mz, "lugar", "") or "")
        caminho = str(getattr(mz, "caminho", "") or "")
        documento = maquina if maquina is not None else MaquinaConfig()
        entrada = entrada_a_entrada.rotulo_da_entrada(
            lugar, caminho=caminho, maquina=documento, controladores=controladores,
        ) if lugar else None
        publicado = ar.get(end) or next(
            (v for k, v in ar.items() if nome_do_jogador.mac(k) == end), None) or {}
        lista = publicado.get("canais_evitados") if isinstance(publicado, dict) else None
        if isinstance(publicado, dict) and isinstance(publicado.get("enlaces"), dict):
            enlaces[end] = publicado["enlaces"]
        if isinstance(lista, list):
            canais_medidos[end] = True
            evitados.extend({"lugar": end, "ini": a, "fim": b} for a, b in _faixas(lista))
        junto = ""
        no = str(getattr(mz, "no", "") or "")
        if no and no in apertadas:
            junto = "colado em outro rádio"
        lugares.append({
            "id": end, "lugar": lugar,
            "nome": nome_dado(nome_dado_ao_adaptador(maquina, end)),
            "entrada": entrada or (DENTRO_DA_MAQUINA if bz is not None else ""),
            "sabido": bz is not None and maquina is not None,
            "no_bluez": bz is not None,
            "hub": bool(getattr(mz, "atras_de_hub", False)),
            "varrendo": bool(getattr(bz, "varrendo", False)) and end != busca_em,
            "junto": junto, "usb3": False,
            "modelo": _modelo_do_radio(mz),
            "conectando": bool(busca_em) and end == busca_em,
            "chegou": [str(m.get("aparelho") or "") for m in movimentos
                       if m.get("estado") == "chegou"
                       and nome_do_jogador.mac(m.get("destino")) == end],
        })
        if caminho:
            portas.append({"id": f"porta-{end}", "caminho": caminho, "usb": "2.0",
                           "ocupa": end, "grupo": _grupo_da_porta(caminho),
                           "rotulo": entrada or caminho})

    endereco_do_caminho = {str(getattr(a, "caminho", "")): nome_do_jogador.mac(a.endereco)
                           for a in adaptadores_bz}
    aparelhos = _aparelhos_da_cena(ctx, st, governador, esperando, aparelhos_bz,
                                   endereco_do_caminho, enderecos)
    _com_a_categoria_do_enlace(aparelhos, enlaces)
    no_ar = (frozenset(_so_hex(a.endereco) for a in aparelhos_bz if a.conectado is True)
             | frozenset(_so_hex(str(c.get("uniq") or "")) for c in ctx.conectados))
    pareados = frozenset(
        (endereco_do_caminho.get(str(a.adaptador), ""), nome_do_jogador.mac(a.endereco))
        for a in aparelhos_bz if a.pareado)
    falhas = _os_que_nao_conectaram(ctx, movimentos, agora, enderecos, no_ar, pareados)
    falhas += _os_que_nao_viraram_controle(
        em_fundo.em_fundo("zumbis", _ler_os_zumbis, 2.0), enderecos, falhas)
    aparelhos += falhas
    no_usb = frozenset(_so_hex(str(c.get("uniq") or "")) for c in ctx.conectados
                       if str(c.get("transport") or "").lower() == "usb")
    aparelhos += _os_desligados(aparelhos_bz, endereco_do_caminho, aparelhos, no_usb,
                                {str(m.get("uniq") or ""): m for m in ctx.mesa})
    for lug in lugares:
        lug["nao_conectou"] = any(f["lugar"] == lug["id"] for f in falhas)
    declaracao_viva = _declaracao()
    declarados = _radios_declarados(declaracao_viva)
    para_id, rotulo_do_tipo = _tipos_de_radio()
    receptores = _dicionario(st.get("radio_receptores"))
    if _DESCOBERTA.chave in _WIFI_NO_GESTO:
        leitura = "wifi"
        na_porta = _o_wifi_esta_ligado(_WIFI_NO_GESTO[_DESCOBERTA.chave][0], redes_lidas)
    else:
        leitura = "mesa-do-gesto"
        na_porta = (None if mesa is None else
                    any(_chave_do_radio(r) == _DESCOBERTA.chave
                        for r in getattr(mesa, "radios", ()) or ()))
    if _DESCOBERTA.sem_leitura(leitura, em_fundo.pendurada(leitura, TETO_DA_LEITURA_NO_GESTO_S)):
        na_porta = None
    _andar_a_descoberta(ar, time.monotonic(), na_porta)
    vizinhos = []
    for r in getattr(mesa, "radios", ()) or ():
        chave = _chave_do_radio(r)
        tipo = declarados.get(chave, "")
        no_do_radio = str(getattr(r, "no", "") or "")
        sugestao = "" if tipo else _sugestao_do_vizinho(no_do_radio, para_id)
        vizinhos.append({"id": chave, "tipo": tipo, "nome": rotulo_do_tipo.get(tipo, ""),
                         "sugestao": sugestao, "sugestao_tipo": para_id.get(sugestao, ""),
                         "no": no_do_radio, "lido": "" if tipo else _lido_do_kernel(no_do_radio),
                         "produto": "" if tipo else _produto_do_no(no_do_radio),
                         "receptor": _e_um_receptor(no_do_radio),
                         "banda": _banda_declarada(declaracao_viva, chave),
                         "saude": receptores.get(f"usb:{chave}")})
        if getattr(r, "caminho", ""):
            portas.append({"id": f"porta-{chave}", "caminho": str(r.caminho),
                           "usb": "3.0" if getattr(r, "usb3", False) else "2.0",
                           "ocupa": chave, "grupo": _grupo_da_porta(str(r.caminho)),
                           "rotulo": str(r.caminho)})
    if _DESCOBERTA.ativa:
        visto = next((v for v in vizinhos if v["id"] == _DESCOBERTA.chave), None)
        if visto is not None:
            _VISTO_NO_GESTO.update({_DESCOBERTA.chave: visto})
    pedido = None
    for end, publicado in governador.items():
        for p in (publicado or {}).get("pedidos") or ():
            pedido = {"uniq": str(p.get("uniq") or ""), "tipo": str(p.get("tipo") or ""),
                      "vagas": [nome_do_jogador.mac(v) for v in p.get("vagas") or ()],
                      "lugar": nome_do_jogador.mac(end)}
            break
        if pedido:
            break
    if pedido:
        quem = str(pedido["uniq"])
        dono = next((a for a in aparelhos if _so_hex(str(a["id"])) == _so_hex(quem)), None)
        pedido["uniq"] = str(dono["id"]) if dono else quem
    pedindo = _quem_pede_para_parear(central, lugares, aparelhos_bz)
    proposta = _a_proposta_da_cena(central.get("proposta"), aparelhos)
    lugares = _na_ordem_do_usuario(lugares)
    aparelhos += _os_acionadores(declaracao_viva, lugares)
    buscas: dict[str, object] = {
        nome_do_jogador.mac(m.get("destino")): (
            str(m.get("aparelho") or ""), float(m.get("quando") or 0.0))
        for m in esperando if nome_do_jogador.mac(m.get("destino"))}
    cena = {
        "lido": bluez is not None or bool(ar) or bool(governador),
        "lugares": lugares, "aparelhos": aparelhos, "evitados": evitados,
        "canais_medidos": canais_medidos, "enlaces": enlaces, "vizinhos": vizinhos,
        "descobrindo_ausente": _o_receptor_tirado(vizinhos),
        "wifi": wifi,
        "portas": portas, "pedido": pedido, "proposta": proposta, "ocupado": ocupado,
        "pedindo": pedindo,
        "cabos_esperando": list(st.get("cabos_esperando") or ()),
        "procurando": (TRAVESSAO_DO_PROCURAR if not isinstance(st.get("radio_central"), dict)
                       else PROCURAR_LIGADO if busca_em else PROCURAR_DESLIGADO),
        "aberto": _o_aberto(lugares, aparelhos, proposta),
        "fechados": frozenset(_FECHADOS),
        "perto": _perto(aparelhos_bz, adaptadores_bz, aparelhos, buscas),
        "quem_recebe": _quem_recebe_da_mesa(ctx, declaracao_viva),
        "colorway_de": _colorways_da_mesa(ctx),
        "modelo_de": _modelos_da_mesa(ctx),
    }
    do_governador: dict[str, dict[str, Any]] = {
        nome_do_jogador.mac(k) or str(k): v for k, v in governador.items()
        if isinstance(v, dict)}
    cena["governador"] = do_governador
    cena["teto_publicado"] = {k: v["n_max"] for k, v in do_governador.items()
                              if isinstance(v.get("n_max"), int)
                              and not isinstance(v.get("n_max"), bool)}
    with medir.parte("ondas"):
        cena["storm"] = em_fundo.em_fundo("storm", _ler_o_storm, STORM_DA_TELA_S)
        cena["diario_do_radio"] = em_fundo.em_fundo("diario-do-radio", _ler_o_diario_do_radio,
                                                    STORM_DA_TELA_S)
        cena["ondas"] = contar_as_ondas(cena, bluez=_OBluezDaTela(aparelhos_bz),
                                        ouvidos=_OUVIDOS_NO_AR, agora=time.monotonic())
    cena["destino_da_central"] = _destino_da_central(cena, st)
    cena["destino_do_conectar"] = _destino_do_conectar(cena)
    cena["acordar"] = _a_resposta_do_acordar(
        em_fundo.em_fundo("bluez-parado", _ler_se_o_radio_parou, 3.0) is True, bool(lugares))
    return cena


def _ler_se_o_radio_parou() -> bool | None:
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations import bluez_dbus

    if bluez_dbus.a_suite_esta_rodando():
        return None
    return not bluez_dbus.dono().responde()


def _a_resposta_do_acordar(parado: bool, ha_lugar: bool) -> dict[str, Any]:
    if not parado:
        _O_ACORDAR["falhou"] = False
        if ha_lugar:
            _O_ACORDAR["ligou_em"] = None
    if _O_ACORDAR["falhou"]:
        return {"frase": BLUETOOTH_NAO_LIGOU}
    ligou_em = _O_ACORDAR["ligou_em"]
    venceu = ligou_em is not None and time.monotonic() - ligou_em >= PRAZO_DOS_ADAPTADORES_S
    if parado:
        return {"frase": BLUETOOTH_NAO_LIGOU} if venceu else {"pulso": True}
    if ligou_em is None:
        return {}
    return {"frase": NENHUM_ADAPTADOR} if venceu else {"pulso": True}


def _acordar_o_radio() -> bool:
    if _ler_se_o_radio_parou() is not True:
        return False
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations import bluez_dbus

    _O_ACORDAR.update(falhou=False, ligou_em=None)
    _O_DESTINO_CHEGOU.clear()
    feita = bluez_dbus.dono().acordar(quem="tela").feita
    em_fundo.esquecer("bluez", "bluez-parado")
    if not feita:
        _O_ACORDAR["falhou"] = True
        raise RuntimeError(BLUETOOTH_NAO_LIGOU)
    _O_ACORDAR["ligou_em"] = time.monotonic()
    return True


def _destino_depois_de_acordar(acordou: bool) -> str:
    if acordou:
        _O_DESTINO_CHEGOU.wait(PRAZO_DOS_ADAPTADORES_S)
    return str(_CENA_NA_TELA.get("destino_do_conectar") or "")


def _onde_espera(lugares: list[dict[str, Any]], aparelhos: list[dict[str, Any]]) -> str | None:
    return next((str(a["lugar"]) for a in aparelhos if a.get("esperando") and a.get("lugar")),
                None) or next((str(lug["id"]) for lug in lugares if lug.get("conectando")), None)


def _o_aberto(lugares: list[dict[str, Any]], aparelhos: list[dict[str, Any]],
              proposta: dict[str, Any] | None = None) -> str | None:
    if len(lugares) == 1:
        return str(lugares[0]["id"])
    escolhido = _ABERTO.get("lugar", "")
    if escolhido is None or escolhido in {str(lug["id"]) for lug in lugares}:
        return str(escolhido) if escolhido else None
    espera = _onde_espera(lugares, aparelhos)
    if espera:
        return espera
    return next((str(lug["id"]) for lug in lugares if lug.get("nao_conectou")), None)


def _chave_da_ordem(endereco: object) -> str:
    perfil._com_o_src()
    from hefesto_dualsense4unix.utils.maquina import chave_do_adaptador

    return chave_do_adaptador(endereco) or ""


def _na_ordem_do_usuario(lugares: list[dict[str, Any]]) -> list[dict[str, Any]]:
    try:
        ordem = [_chave_da_ordem(chave) for chave in _ordem_gravada()]
        ordem = [chave for chave in ordem if chave] or _a_ordem_de_antes(lugares)
    except Exception:
        ordem = []
    if not ordem:
        return lugares
    posicao = {chave: i for i, chave in enumerate(ordem)}
    return sorted(
        lugares, key=lambda lug: posicao.get(_chave_da_ordem(lug.get("id")), len(posicao)))


def _ordem_gravada() -> list[str]:
    perfil._com_o_src()
    from hefesto_dualsense4unix.utils.maquina import carregar_maquina, ordem_dos_adaptadores

    return ordem_dos_adaptadores(carregar_maquina())


def _a_ordem_de_antes(lugares: list[dict[str, Any]]) -> list[str]:
    perfil._com_o_src()
    from hefesto_dualsense4unix.app.gui_prefs import a_ordem_dos_adaptadores_de_antes

    de_antes = a_ordem_dos_adaptadores_de_antes()
    if not de_antes:
        return []
    por_chave: dict[str, str] = {}
    for lug in lugares:
        chave = _chave_da_ordem(lug.get("id"))
        for antiga in (str(lug.get("lugar") or ""), str(lug.get("id") or "")):
            if antiga and chave:
                por_chave.setdefault(antiga, chave)
    return list(dict.fromkeys(por_chave[c] for c in de_antes if c in por_chave))


def _faixas(canais: list[Any]) -> list[tuple[int, int]]:
    faixas: list[tuple[int, int]] = []
    for c in sorted({int(c) for c in canais if isinstance(c, int) and 0 <= c < CANAIS_DO_BT}):
        if faixas and faixas[-1][1] == c:
            faixas[-1] = (faixas[-1][0], c + 1)
        else:
            faixas.append((c, c + 1))
    return faixas


def _grupo_da_porta(caminho: str) -> str:
    pai = caminho.rsplit(".", 1)[0] if "." in caminho else ""
    return pai or "Direto no computador"


def _ainda_espera(m: dict[str, Any], agora: float, busca_em: str = "") -> bool:
    if m.get("estado") != "esperando":
        return False
    if not m.get("aparelho") and busca_em:
        return True
    return agora - _prazo_desde(m) <= ESPERA_NA_TELA_S


def _prazo_desde(m: dict[str, Any]) -> float:
    return float(m.get("prazo_desde") or m.get("quando") or 0.0)


_NAO_CHEGOU_NA_CENTRAL = "nao_chegou"
_RECUSA_DA_CENTRAL = "ocupado"
_DISPENSADOS: set[str] = set()


def _os_que_nao_conectaram(ctx: Contexto, movimentos: list[dict[str, Any]], agora: float,
                           enderecos: list[str],
                           no_ar: frozenset[str] = frozenset(),
                           pareados: frozenset[tuple[str, str]] = frozenset(),
                           ) -> list[dict[str, Any]]:
    da_mesa = {_so_hex(str(e.get("uniq") or "")): e for e in ctx.mesa}
    nomes = nome_do_jogador.nomes_dos_donos()
    linhas: list[dict[str, Any]] = []
    for m in movimentos:
        aparelho = nome_do_jogador.mac(m.get("aparelho")) if m.get("aparelho") else ""
        destino = nome_do_jogador.mac(m.get("destino"))
        if not aparelho or destino not in enderecos or _so_hex(aparelho) in no_ar:
            continue
        idade = agora - float(m.get("quando") or 0.0)
        estado = str(m.get("estado") or "")
        motivo = str(m.get("motivo") or "")
        falhou = ((estado == _NAO_CHEGOU_NA_CENTRAL
                   and motivo not in (_RECUSA_DA_CENTRAL, _central_do_radio.MOTIVO_DESLIGADA))
                  or (estado == "esperando" and agora - _prazo_desde(m) > ESPERA_NA_TELA_S))
        if not falhou or idade > LEMBRA_O_NAO_CONECTOU_S:
            continue
        eu = da_mesa.get(_so_hex(aparelho), {})
        classe = m.get("classe")
        tipo = ("controle" if m.get("e_controle", True)
                else _tipo_do_aparelho(str(m.get("icone") or ""),
                                       classe if isinstance(classe, int) else None,
                                       m.get("aparencia")))
        linhas.append({
            "id": f"nao-conectou-{_so_hex(destino)}-{_so_hex(aparelho)}", "aparelho": aparelho,
            "tipo": tipo, "lugar": destino,
            "nome": ((tipo == "controle" and nome_do_jogador.o_nome_de(nomes, aparelho))
                     or str(m.get("nome") or "")),
            "modalias": str(m.get("modalias") or ""), **_a_cara_do_controle(eu),
            "rotulo": ("DualSense" if tipo == "controle"
                       else nome_do_tipo(tipo)),
            "nao_conectou": True, "esperando": False, "fixo": True,
            "pareado_aqui": (destino, aparelho) in pareados,
        })
    return linhas


def _ler_os_zumbis() -> dict[str, Any]:
    perfil._com_o_src()
    from hefesto_dualsense4unix.daemon.subsystems.conexoes import ler_o_diario

    return ler_o_diario()


def _os_que_nao_viraram_controle(diario: dict[str, Any] | None, enderecos: list[str],
                                 falhas: list[dict[str, Any]]) -> list[dict[str, Any]]:
    perfil._com_o_src()
    from hefesto_dualsense4unix.daemon.subsystems.conexoes import o_diario_e_fresco

    volta = diario if isinstance(diario, dict) else {}
    fresca = o_diario_e_fresco(volta)

    def pares(chave: str) -> list[tuple[str, str]]:
        return [(nome_do_jogador.mac(link.get("adaptador")),
                 _so_hex(str(link.get("controle") or "")))
                for link in volta.get(chave) or () if isinstance(link, dict)]

    derrubados = set(pares("derrubados")) if fresca else set()
    presos = [par for par in (pares("zumbis") if fresca else [])
              if par not in derrubados and par[0] in enderecos and par[1]]
    chaves = {f"zumbi|{lugar}|{quem}" for lugar, quem in presos}
    if fresca:
        for velha in [c for c in _DISPENSADOS if c.startswith("zumbi|") and c not in chaves]:
            _DISPENSADOS.discard(velha)
    ja = {(str(f.get("lugar") or ""), _so_hex(str(f.get("aparelho") or ""))) for f in falhas}
    linhas: list[dict[str, Any]] = []
    vistos: set[tuple[str, str]] = set()
    for lugar, quem in presos:
        chave = f"zumbi|{lugar}|{quem}"
        if (lugar, quem) in ja or (lugar, quem) in vistos or chave in _DISPENSADOS:
            continue
        vistos.add((lugar, quem))
        linhas.append({
            "id": f"nao-virou-{_so_hex(lugar)}-{quem}", "aparelho": "",
            "tipo": "controle", "lugar": lugar, "nome": "", "modalias": "",
            "jogador": None, "rotulo": "DualSense", "cor": "", "cor_nome": "",
            "nao_conectou": True, "chave": chave, "esperando": False, "fixo": True,
        })
    return linhas


def _a_cara_do_controle(eu: dict[str, Any]) -> dict[str, Any]:
    cor = _hex_do_plastico(str(eu.get("cor") or ""))
    nome_da_cor = nome_sem_dono(eu.get("nome"))
    return {
        "jogador": eu.get("jogador"),
        "cor": cor if cor.startswith("#") else "",
        "cor_nome": "" if nome_da_cor == CONTROLE_SEM_NOME else nome_da_cor,
    }


def _os_desligados(aparelhos_bz: tuple[Any, ...], endereco_do_caminho: dict[str, str],
                   ja: list[dict[str, Any]],
                   no_usb: frozenset[str] = frozenset(),
                   da_mesa: dict[str, dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    no_ar = {_so_hex(a.endereco) for a in aparelhos_bz if a.conectado is True}
    vivos = {_so_hex(str(a["id"])) for a in ja if not a.get("nao_conectou")}
    falhas = {(_so_hex(str(a.get("aparelho") or "")), a["lugar"])
              for a in ja if a.get("nao_conectou")}
    nomes = nome_do_jogador.nomes_dos_aparelhos(aparelhos_bz)
    vistos: set[tuple[str, str]] = set()
    fora: list[dict[str, Any]] = []
    for a in aparelhos_bz:
        lugar = endereco_do_caminho.get(str(a.adaptador), "")
        h = _so_hex(a.endereco)
        if (a.pareado is not True or a.conectado is True or not lugar or h in no_ar
                or h in vivos or (h, lugar) in falhas or (h, lugar) in vistos):
            continue
        vistos.add((h, lugar))
        alias = str(a.nome or "")
        alias = "" if ALIAS_QUE_E_ENDERECO.fullmatch(alias) else alias
        if em_fundo.e_controle_do_bluez(a):
            tipo, nome = "controle", nomes.get(nome_do_jogador.mac(a.endereco), "")
            rotulo = "DualSense"
        else:
            tipo = _tipo_que_o_usuario_disse(a.endereco) or _tipo_do_aparelho(
                str(getattr(a, "icone", "") or ""), a.classe, getattr(a, "aparencia", None))
            nome, rotulo = alias, alias or nome_do_tipo(tipo)
        no_cabo = tipo == "controle" and h in no_usb
        cara = _a_cara_do_controle(next(
            (m for u, m in (da_mesa or {}).items() if _so_hex(u) == h), {})) if no_cabo else {}
        if tipo == "controle" and not cara.get("cor_nome"):
            cara["cor_nome"] = _cor_declarada_de(a.endereco)
        if cara.get("jogador") and rotulo == "DualSense":
            rotulo = f"Player {cara['jogador']}"
        fora.append({
            "id": nome_do_jogador.mac(a.endereco), "aparelho": nome_do_jogador.mac(a.endereco),
            "tipo": tipo,
            "lugar": lugar, "nome": nome, "rotulo": rotulo,
            "modalias": str(a.modalias or ""), "desligado": True,
            "usb": no_cabo, "esperando": False, "fixo": True, **cara,
        })
    return fora


def _com_dois_pontos(valor: object) -> str:
    h = _so_hex(str(valor or ""))
    return ":".join(h[i:i + 2] for i in range(0, 12, 2)) if len(h) == 12 else ""


def _esquecer_o_pareamento(lugar: str, aparelho: str) -> Any:
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations import gesto_de_pareamento

    return gesto_de_pareamento.esquecer_o_pareamento(
        _com_dois_pontos(lugar), _com_dois_pontos(aparelho), quem="tela")


def _a_taxa_da_ponte(da_ponte: dict[tuple[str, str], dict[str, Any]], uniq: str,
                     ponte: object) -> dict[str, Any]:
    tipo = {"som": "som", "haptica": "vibracao"}.get(str(ponte), "")
    publicada = da_ponte.get((_so_hex(uniq), tipo)) if tipo else None
    if publicada is None:
        return {"hz_ponte": None, "ponte_cedendo": False}
    hz = publicada.get("hz")
    return {"hz_ponte": hz if isinstance(hz, (int, float)) else None,
            "ponte_cedendo": bool(publicada.get("cedendo"))}


def _a_proposta_da_cena(
    publicada: object, aparelhos: list[dict[str, Any]]
) -> dict[str, Any] | None:
    if not isinstance(publicada, dict) or not publicada:
        return None
    dono = next((a for a in aparelhos
                 if _so_hex(a["id"]) == _so_hex(str(publicada.get("controle") or ""))), None)
    if dono is None:
        return None
    pelo_sinal = ({"pelo_sinal": True, "sinal_aqui": publicada.get("sinal_aqui"),
                   "sinal_la": publicada.get("sinal_la")} if publicada.get("pelo_sinal") else {})
    pelo_ruido = {"pelo_ruido": True} if publicada.get("pelo_ruido") else {}
    return {"controle": dono["id"], "destino": nome_do_jogador.mac(publicada.get("destino")),
            **pelo_sinal, **pelo_ruido}


def _aparelhos_da_cena(ctx: Contexto, st: dict[str, Any], governador: dict[str, Any],
                       esperando: list[dict[str, Any]], aparelhos_bz: tuple[Any, ...],
                       endereco_do_caminho: dict[str, str],
                       enderecos: list[str]) -> list[dict[str, Any]]:
    da_mesa = {str(m.get("uniq") or ""): m for m in ctx.mesa}
    alem = {_so_hex(str(p.get("uniq") or "")): (p.get("tipo"), bool(p.get("alem_do_limite")))
            for publicado in governador.values()
            for p in _dicionario(publicado).get("pontes") or ()}
    pausada = {_so_hex(str(p.get("uniq") or "")): bool(p.get("pausada_pelo_sinal"))
               for publicado in governador.values()
               for p in _dicionario(publicado).get("pontes") or ()}
    da_ponte = {(_so_hex(str(p.get("uniq") or "")), str(p.get("tipo") or "")): p
                for publicado in governador.values()
                for p in _dicionario(publicado).get("pontes") or ()}
    ordem_da_vaga = {_so_hex(str(p.get("uniq") or "")): i
                     for publicado in governador.values()
                     for i, p in enumerate(_dicionario(publicado).get("pontes") or ())}
    sem_ar = {_so_hex(str(u or "")) for publicado in governador.values()
              for u in _dicionario(publicado).get("sem_ar") or ()}
    alias = nome_do_jogador.nomes_dos_aparelhos(aparelhos_bz)
    fora: list[dict[str, Any]] = []
    vistos: set[str] = set()
    for c in st.get("controllers") or ():
        if not isinstance(c, dict) or str(c.get("transport") or "").lower() != "bt":
            continue
        uniq = str(c.get("uniq") or "")
        adaptador = nome_do_jogador.mac(c.get("adaptador"))
        if not uniq or adaptador not in enderecos:
            continue
        eu = da_mesa.get(uniq) or {}
        audio = _dicionario(c.get("audio"))
        ponte = c.get("ponte_do_radio")
        tipo_gov, passou = alem.get(_so_hex(uniq), (None, False))
        if ponte not in ("som", "haptica") and tipo_gov in ("som", "vibracao"):
            ponte = "som" if tipo_gov == "som" else "haptica"
        nome_bz = alias.get(nome_do_jogador.mac(uniq), "")
        vaga: dict[str, Any] = {}
        if _so_hex(uniq) in ordem_da_vaga:
            vaga["ordem_da_vaga"] = ordem_da_vaga[_so_hex(uniq)]
        fora.append({
            **vaga,
            "id": uniq, "tipo": "controle", "lugar": adaptador,
            "nome": nome_bz, **_a_cara_do_controle(eu),
            "rotulo": f"Player {eu['jogador']}" if eu.get("jogador") else "DualSense",
            "mic": (not audio.get("mic_mudo")) if "mic_mudo" in audio
            else bool(c.get("hz_voz")),
            "ponte": ponte if ponte in ("som", "haptica") else None, "alem": passou,
            "sem_ponte": str(c.get("ponte_porque") or ""),
            "sem_ar": _so_hex(uniq) in sem_ar,
            "pede_ponte": True, "pelo_motor": c.get("corpo_pelo_motor"),
            "hz_mov": c.get("hz_movimento"), "hz_voz": c.get("hz_voz"),
            "sinal": c.get("sinal_dbm"), "haptica_no_ar": bool(c.get("haptica_no_ar")),
            "ponte_pausada": pausada.get(_so_hex(uniq), False),
            **_a_taxa_da_ponte(da_ponte, uniq, ponte),
            "esperando": False, "fixo": False,
        })
        vistos.add(_so_hex(uniq))
    for m in esperando:
        quem = _so_hex(str(m.get("aparelho") or ""))
        if not quem:
            continue
        ja = next((a for a in fora if _so_hex(a["id"]) == quem), None)
        if ja is not None:
            ja.update(lugar=nome_do_jogador.mac(m.get("destino")), esperando=True)
            continue
        eu = next((m2 for u, m2 in da_mesa.items() if _so_hex(u) == quem), {})
        classe = m.get("classe")
        tipo = ("controle" if m.get("e_controle")
                else _tipo_do_aparelho(str(m.get("icone") or ""),
                                       classe if isinstance(classe, int) else None,
                                       m.get("aparencia")))
        fora.append({"id": str(m.get("aparelho")), "tipo": tipo,
                     "lugar": nome_do_jogador.mac(m.get("destino")),
                     "nome": ((tipo == "controle" and alias.get(quem.upper()))
                              or str(m.get("nome") or "")),
                     "modalias": str(m.get("modalias") or ""),
                     **_a_cara_do_controle(eu),
                     "rotulo": f"Player {eu['jogador']}" if eu.get("jogador") else "",
                     "esperando": True, "fixo": False})
        vistos.add(quem)
    for a in aparelhos_bz:
        endereco = nome_do_jogador.mac(a.endereco)
        adaptador = endereco_do_caminho.get(str(a.adaptador), "")
        if (not a.conectado or not adaptador or _so_hex(endereco) in vistos
                or f"V{VID_SONY_TEXTO.upper()}" in str(getattr(a, "modalias", "")).upper()):
            continue
        a_declarada = _tipo_que_o_usuario_disse(endereco)
        fora.append({"id": endereco,
                     "tipo": a_declarada or _tipo_do_aparelho(getattr(a, "icone", ""), a.classe,
                                                       getattr(a, "aparencia", None)),
                     "tipo_do_usuario": bool(a_declarada),
                     "lugar": adaptador,
                     "nome": str(a.nome or ""), "rotulo": str(a.nome or ""),
                     "pareado": a.pareado is True,
                     "esperando": False, "fixo": False})
        vistos.add(_so_hex(endereco))
    return fora


_CHEGADAS: dict[str, tuple[object, dict[str, int]]] = {}
_NUMERO_DA_CHEGADA = [0]


def _na_ordem_da_chegada(vistos: dict[tuple[str, str], dict[str, Any]],
                         buscas: dict[str, object]) -> list[dict[str, Any]]:
    for onde in set(_CHEGADAS) | {onde for onde, _ in vistos} | set(buscas):
        guardada = _CHEGADAS.get(onde)
        if guardada is None or guardada[0] != buscas.get(onde):
            _CHEGADAS[onde] = (buscas.get(onde), {})
    for onde, (_busca, ordem) in list(_CHEGADAS.items()):
        for quem in [q for q in ordem if (onde, q) not in vistos]:
            del ordem[quem]
        if not ordem and onde not in buscas and not any(o == onde for o, _ in vistos):
            del _CHEGADAS[onde]
    novos = sorted((par for par in vistos if par[1] not in _CHEGADAS[par[0]][1]),
                   key=lambda par: -(vistos[par]["forca"] or -999))
    for onde, quem in novos:
        _NUMERO_DA_CHEGADA[0] += 1
        _CHEGADAS[onde][1][quem] = _NUMERO_DA_CHEGADA[0]
    return sorted(vistos.values(),
                  key=lambda a: _CHEGADAS[a["adaptador"]][1][str(a["id"])])


def _perto(aparelhos_bz: tuple[Any, ...], adaptadores_bz: tuple[Any, ...],
           ja: list[dict[str, Any]],
           buscas: dict[str, object] | None = None) -> list[dict[str, Any]]:
    ligados = {_so_hex(a["id"]) for a in ja}
    adaptador_de = {str(getattr(a, "caminho", "")): nome_do_jogador.mac(a.endereco)
                    for a in adaptadores_bz}
    nomes = nome_do_jogador.nomes_dos_aparelhos(aparelhos_bz)
    vistos: dict[tuple[str, str], dict[str, Any]] = {}
    for a in aparelhos_bz:
        onde = adaptador_de.get(str(a.adaptador), "")
        if not onde or a.conectado or a.rssi is None or _so_hex(a.endereco) in ligados:
            continue
        tipo = ("controle" if em_fundo.e_controle_do_bluez(a)
                else _tipo_do_aparelho(getattr(a, "icone", ""), a.classe,
                                       getattr(a, "aparencia", None)))
        dado = nomes.get(nome_do_jogador.mac(a.endereco))
        desenho = desenho_do_aparelho(tipo, a.classe, getattr(a, "aparencia", None),
                                      dado or getattr(a, "nome", ""), getattr(a, "uuids", ()))
        vistos[(onde, nome_do_jogador.mac(a.endereco))] = {
            "id": nome_do_jogador.mac(a.endereco), "adaptador": onde,
            "nome": dado or (nome_sem_dono(_cor_declarada_de(a.endereco)) if tipo == "controle"
                             else SEM_NOME
                             if desenho == "outro" else desenho_do_achado({"desenho": desenho})[1]),
            "tipo": tipo, "desenho": desenho, "forca": a.rssi, "conhecido": bool(a.pareado),
        }
    return _na_ordem_da_chegada(vistos, dict(buscas or {}))


def _os_que_o_bluez_conhece(cena: dict[str, Any]) -> list[dict[str, Any]]:
    return [lug for lug in cena["lugares"] if lug.get("no_bluez", True)]


def _destino_do_conectar(cena: dict[str, Any]) -> str:
    conhecidos = _os_que_o_bluez_conhece(cena)
    if not conhecidos:
        return ""
    aberto = o_lugar_aberto(cena, pelo_ligado=False)
    if aberto in {lug["id"] for lug in conhecidos}:
        return aberto
    return str(cena.get("destino_da_central") or conhecidos[0]["id"])


def _destino_da_central(cena: dict[str, Any], st: dict[str, Any]) -> str:
    conhecidos = _os_que_o_bluez_conhece(cena)
    if not conhecidos:
        return ""
    with contextlib.suppress(Exception):
        perfil._com_o_src()
        from hefesto_dualsense4unix.integrations import plano_de_radio

        controles = [c for c in st.get("controllers") or ()
                     if isinstance(c, dict) and c.get("adaptador")]
        planos = plano_de_radio.plano_por_adaptador(
            controles, adaptadores=[str(lug["id"]).lower() for lug in conhecidos])
        ordem = plano_de_radio.ordem_dos_destinos(
            planos, varrendo=[lug["id"] for lug in conhecidos if lug.get("varrendo")])
        if ordem:
            return nome_do_jogador.mac(ordem[0].endereco)
    return str(conhecidos[0]["id"])


_CENA_NA_TELA: dict[str, Any] = {}
_ABERTO: dict[str, Any] = {}
_FECHADOS: set[str] = set()


def _escolher_na_tela(lid: str) -> None:
    _abrir_na_tela(lid)
    _ABERTO["escolhido"] = lid


def _abrir_na_tela(lid: str | None) -> None:
    if _ABERTO.get("escolhido") != lid:
        _ABERTO.pop("escolhido", None)
    _ABERTO["lugar"] = lid
    _CENA_NA_TELA["aberto"] = lid
    if lid:
        _FECHADOS.discard(str(lid))
        _CENA_NA_TELA["fechados"] = frozenset(_FECHADOS)
    _CENA_NA_TELA["destino_do_conectar"] = lid or _CENA_NA_TELA.get("destino_da_central", "")


def _laco() -> Any:
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations import entrada_a_entrada

    return entrada_a_entrada.o_laco()


def contador_da_cerimonia(passo: object, total: object) -> str:
    return f"Entrada {passo} de {total}"


def _campos_da_cerimonia() -> dict[str, Any]:
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations import entrada_a_entrada as ee
    from hefesto_dualsense4unix.interface import calibracao_das_entradas as calib

    foto = _laco().foto_sem_esperar()
    contador, quem = "", ""
    if foto.get("estado") == ee.SENTADA:
        contador = (f'{contador_da_cerimonia(foto.get("passo"), foto.get("total"))} '
                    f'<span class="pt">·</span> {calib.SEM_SAIR_DA_CADEIRA}')
        pergunta = foto.get("pergunta") or {}
        quem = (f'{_x(pergunta.get("especie") or "")} <span class="pt">·</span> '
                f'<code>{_x(pergunta.get("caminho") or "")}</code>') if pergunta else ""
    elif foto.get("estado") == ee.EM_PE:
        contador = contador_da_cerimonia(foto.get("passo"), foto.get("total"))
        quem = calib.PROCURANDO
    nada = _monta().NADA_A_DIZER
    return {"entrada-tela": foto.get("tela") or "", "entrada-contador": contador or nada,
            "entrada-quem": quem or nada}


def campos_do_radio(ctx: Contexto) -> dict[str, Any]:
    global _CENA_NA_TELA
    medir = _a_medida()
    with medir.parte("cena"):
        cena = cena_do_radio(ctx)
    _CENA_NA_TELA = cena
    if cena.get("destino_do_conectar"):
        _O_DESTINO_CHEGOU.set()
    with medir.parte("seção"):
        campos = campos_da_secao(cena, segurar=True)
    with medir.parte("cerimônia"), contextlib.suppress(Exception):
        campos.update(_campos_da_cerimonia())
    with medir.parte("acionador"):
        campos.update(campos_do_acionador(cena))
    return campos


def _lugar_na_tela(o: dict[str, Any]) -> dict[str, Any]:
    alvo = str(o.get("alvo") or "")
    lug = next((lg for lg in _CENA_NA_TELA.get("lugares", ()) if lg["id"] == alvo), None)
    if not isinstance(lug, dict):
        raise ValueError(f"o clique não disse um adaptador que está na tela ({alvo!r})")
    return lug


def _aparelho_na_tela(alvo: str) -> dict[str, Any]:
    ap = next((a for a in _CENA_NA_TELA.get("aparelhos", ()) if a["id"] == alvo), None)
    if not isinstance(ap, dict):
        raise ValueError(f"o clique não disse um aparelho que está na tela ({alvo!r})")
    return ap


@gesto("08-conexoes.html", "abrir-adaptador")
def abrir_adaptador(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    lid = str(_lugar_na_tela(o)["id"])
    lugares = _CENA_NA_TELA.get("lugares") or ()
    if len(lugares) < 2:
        return {"armou": True}
    if lid in lugares_fechados(_CENA_NA_TELA) or _lugar_vazio(_CENA_NA_TELA, lid):
        _abrir_na_tela(lid)
        return {"armou": True}
    _FECHADOS.update(str(lug["id"]) for lug in lugares)
    _CENA_NA_TELA["fechados"] = frozenset(_FECHADOS)
    _abrir_na_tela(None)
    return {"armou": True}


@gesto("08-conexoes.html", "adaptador-reordenar", grava="guardar_ordem_dos_adaptadores")
def adaptador_reordenar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    ids = str(o.get("valor") or "").split()
    na_tela = {str(lug["id"]): lug for lug in _CENA_NA_TELA.get("lugares") or ()}
    if not ids or any(i not in na_tela for i in ids):
        raise ValueError(f"a ordem não disse os adaptadores da tela ({ids!r})")
    perfil._com_o_src()
    from hefesto_dualsense4unix.app.gui_prefs import esquecer_a_ordem_dos_adaptadores_de_antes
    from hefesto_dualsense4unix.utils.maquina import guardar_ordem_dos_adaptadores

    if not guardar_ordem_dos_adaptadores(ids):
        raise RuntimeError("a ordem das caixas não foi gravada")
    esquecer_a_ordem_dos_adaptadores_de_antes()
    em_fundo.esquecer("maquina")
    _CENA_NA_TELA["lugares"] = [na_tela[i] for i in ids] + [
        lug for i, lug in na_tela.items() if i not in ids]


def _gravar_o_nome(endereco: str, nome: str) -> Any:
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations.entrada_a_entrada import dar_nome_ao_adaptador

    feito = dar_nome_ao_adaptador(endereco, nome)
    em_fundo.esquecer("maquina")
    _reler_a_declaracao()
    return feito


NADA_A_GRAVAR = {"nada_a_gravar": True}


def _so_o_foco(o: dict[str, Any]) -> bool:
    return str(o.get("evento") or "") == "click"


@gesto("08-conexoes.html", GESTO_DO_APELIDO, grava="dar_nome_ao_adaptador")
def adaptador_renomear(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    if _so_o_foco(o):
        return {"armou": True}
    lug = _lugar_na_tela(o)
    novo = nome_dado(str(o.get("valor") or ""))
    if novo == str(lug.get("nome") or ""):
        return dict(NADA_A_GRAVAR)
    feito = _gravar_o_nome(str(lug["id"]), novo)
    if not getattr(feito, "gravou", False):
        raise RuntimeError("o nome não foi gravado")
    return None


def _alias_do_aparelho(endereco: str, nome: str) -> Any:
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations import bluez_dbus

    dono = bluez_dbus.dono()
    caminhos = dono.caminhos_do_aparelho(endereco)
    if not caminhos:
        raise RuntimeError("o Bluetooth do sistema não achou este aparelho agora")
    escritas = [dono.escrever_propriedade(
        caminho, bluez_dbus.APARELHO, "Alias", "s", nome, quem="tela") for caminho in caminhos]
    em_fundo.esquecer("bluez")
    return next((e for e in escritas if getattr(e, "feita", False)), escritas[0])


def _dar_o_nome_ao_controle(endereco: str, nome: str) -> None:
    perfil._com_o_src()
    from hefesto_dualsense4unix.utils.maquina import gravar_o_nome_do_controle

    if not gravar_o_nome_do_controle(endereco, nome or None):
        raise RuntimeError("o nome não foi gravado")
    em_fundo.esquecer("maquina")
    _reler_a_declaracao()
    with contextlib.suppress(Exception):
        _alias_do_aparelho(endereco, nome)


def _o_controle_do_endereco(alvo: str) -> dict[str, Any] | None:
    from hefesto_dualsense4unix.utils.maquina import chave_do_controle

    chave = chave_do_controle(alvo)
    if chave is None:
        return None
    bluez = em_fundo.em_fundo("bluez", em_fundo.ler_o_bluez, 3.0)
    do_bluez = any(_so_hex(a.endereco) == chave and em_fundo.e_controle_do_bluez(a)
                   for a in (bluez[1] if bluez else ()))
    if not do_bluez and chave not in getattr(_declaracao(), "controles", {}):
        return None
    return {"id": alvo, "tipo": "controle",
            "nome": nome_do_jogador.nomes_dos_donos().get(nome_do_jogador.mac(alvo), "")}


@gesto("08-conexoes.html", "aparelho-renomear", grava="escrever_propriedade")
def aparelho_renomear(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    if _so_o_foco(o):
        return {"armou": True}
    alvo = str(o.get("alvo") or "")
    ap = next((a for a in _CENA_NA_TELA.get("aparelhos", ()) if a["id"] == alvo), None) \
        or _o_controle_do_endereco(alvo) or _aparelho_na_tela(alvo)
    novo = str(o.get("valor") or "").strip()
    if ap.get("tipo") == "controle":
        novo = nome_dado(novo)
    if novo == str(ap.get("nome") or ""):
        return dict(NADA_A_GRAVAR)
    if ap.get("tipo") == TIPO_ENTRADA:
        _declarar_o_acionador(p, {"acionadores": {str(ap["chave"]): {"nome": novo or None}}})
        return None
    endereco = norm_mac(str(ap["id"])) or ""
    endereco = ":".join(endereco[i:i + 2] for i in range(0, 12, 2)).upper() \
        if len(endereco) == 12 and ":" not in endereco else endereco.upper()
    if ap.get("tipo") == "controle":
        _dar_o_nome_ao_controle(endereco, novo)
        return None
    escrita = _alias_do_aparelho(endereco, novo)
    if not getattr(escrita, "feita", False):
        raise RuntimeError("o Bluetooth do sistema não gravou o nome novo")
    return None


def _mover(p: Any, aparelho: str | None, destino: str) -> dict[str, Any]:
    if _CENA_NA_TELA.get("ocupado"):
        raise RuntimeError("outro movimento está esperando PS + Create")
    _acordar_o_radio()
    return _pedir_ao_radio(p, aparelho, destino)


def _dizer_o_destino(aparelho: str, destino: str) -> None:
    from hefesto_dualsense4unix.core.formas_do_endereco import mascarar_endereco

    quem = mascarar_endereco(_com_dois_pontos(aparelho)) if aparelho else "o próximo controle"
    print(f"[destino] {PAGINA} · {quem} → {mascarar_endereco(_com_dois_pontos(destino))}",
          flush=True)


def _pedir_ao_radio(p: Any, aparelho: str | None, destino: str) -> dict[str, Any]:
    parametros: dict[str, Any] = {"destino": destino}
    if aparelho:
        parametros["aparelho"] = aparelho
    _dizer_o_destino(aparelho or "", destino)
    resposta = p.resultado("radio.mover", **parametros)
    status = str((resposta or {}).get("status") or "") if isinstance(resposta, dict) else ""
    if status != "ok":
        raise RuntimeError(f"o rádio não aceitou agora ({status or 'sem resposta'})")
    return {"armou": True}


@gesto("08-conexoes.html", "confirmar-mudanca", grava="radio.mover")
def confirmar_mudanca(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    alvo, destino = str(o.get("alvo") or ""), str(o.get("destino") or "")
    if not alvo or not destino:
        raise ValueError("a pergunta não disse quem vai nem para onde")
    feito = _mover(p, alvo, destino)
    _abrir_na_tela(destino)
    return feito


def _ligar_aqui(p: Any, uniq: str) -> None:
    resposta = p.resultado("radio.ponte.ligar_aqui", uniq=uniq)
    if not isinstance(resposta, dict) or resposta.get("status") != "ok":
        raise RuntimeError("a ponte não subiu aqui")


@gesto("08-conexoes.html", "ligar-mesmo-assim", grava="radio.ponte.ligar_aqui")
def ligar_mesmo_assim(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    alvo = str(o.get("alvo") or "")
    if not alvo:
        raise ValueError("a pergunta não disse qual controle")
    _ligar_aqui(p, alvo)


@gesto("08-conexoes.html", "conectar-aparelho", grava="radio.mover")
def conectar_aparelho(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    alvo = str(o.get("alvo") or "")
    if not alvo:
        _ABERTO.pop("escolhido", None)
        acordou = _acordar_o_radio()
        destino = "" if acordou else str(_CENA_NA_TELA.get("destino_do_conectar") or "")
        if destino and _CENA_NA_TELA.get("procurando") == PROCURAR_DESLIGADO:
            _ligar_a_busca(p, True, destino, palpite=True)
            _abrir_na_tela(destino)
        return _so_abre()
    escolha = _escolher_na_busca(p, alvo)
    if escolha is not None:
        return escolha
    destino = str(_CENA_NA_TELA.get("destino_do_conectar") or "")
    if not destino:
        raise RuntimeError("não há adaptador Bluetooth para conectar")
    feito = _mover(p, alvo, destino)
    _abrir_na_tela(destino)
    return feito


def _escolher_na_busca(p: Any, alvo: str) -> dict[str, Any] | None:
    busca = _onde_espera(_CENA_NA_TELA.get("lugares") or [], _CENA_NA_TELA.get("aparelhos") or [])
    if not busca:
        return None
    escolhido = str(_ABERTO.get("escolhido") or "")
    if any(str(lug["id"]) == escolhido for lug in _CENA_NA_TELA.get("lugares") or ()):
        busca = escolhido
    feito = _pedir_ao_radio(p, alvo, busca)
    _abrir_na_tela(busca)
    return feito


@gesto("08-conexoes.html", "parear-aparelho", grava="radio.mover")
def parear_aparelho(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    alvo = str(o.get("alvo") or "")
    if not alvo:
        raise ValueError("o clique não disse qual aparelho")
    escolha = _escolher_na_busca(p, alvo)
    if escolha is not None:
        return escolha
    return _mover(p, alvo, str(_CENA_NA_TELA.get("destino_do_conectar") or ""))


@gesto("08-conexoes.html", "escolher-adaptador", grava="radio.mover")
def escolher_adaptador(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    lug = _lugar_na_tela(o)
    lid = str(lug["id"])
    busca = _onde_espera(_CENA_NA_TELA.get("lugares") or [], _CENA_NA_TELA.get("aparelhos") or [])
    antes = dict(_ABERTO)
    _escolher_na_tela(lid)
    try:
        if busca:
            return _pedir_ao_radio(p, None, lid)
        if _CENA_NA_TELA.get("procurando") == PROCURAR_DESLIGADO:
            return _ligar_a_busca(p, True, lid)
    except Exception:
        _abrir_na_tela(antes.get("lugar"))
        _ABERTO.clear()
        _ABERTO.update(antes)
        raise
    return {"armou": True}


def _linha_na_tela(o: dict[str, Any]) -> dict[str, Any]:
    alvo = str(o.get("alvo") or "")
    lugar = str(o.get("lugar") or o.get("destino") or "")
    ap = next((a for a in _CENA_NA_TELA.get("aparelhos", ())
               if a["id"] == alvo and (not lugar or a.get("lugar") == lugar)), None)
    if not isinstance(ap, dict):
        raise ValueError(f"o clique não disse uma linha que está na tela ({alvo!r}, {lugar!r})")
    return ap


@gesto("08-conexoes.html", "tentar-de-novo", grava="radio.mover")
def tentar_de_novo(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    lug = _lugar_na_tela(o)
    lid = str(lug["id"])
    linhas = [ap for ap in _CENA_NA_TELA.get("aparelhos", ())
              if ap.get("nao_conectou") and ap.get("lugar") == lid]
    pedida = str(o.get("linha") or "")
    linha = next((ap for ap in linhas if ap["id"] == pedida), linhas[0] if linhas else None)
    outro = (str(linha.get("aparelho") or "")
             if linha is not None and linha.get("tipo") != "controle" else "")
    feito = _mover(p, outro, lid) if outro else _ligar_a_busca(p, True, lid)
    if linha is not None and not outro:
        with contextlib.suppress(Exception):
            _tirar_a_linha(p, linha)
    _abrir_na_tela(lid)
    return feito


@gesto("08-conexoes.html", "parear-de-novo", grava="esquecer_o_pareamento")
def parear_de_novo(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    lug = _lugar_na_tela(o)
    lid = str(lug["id"])
    linhas = [ap for ap in _CENA_NA_TELA.get("aparelhos", ())
              if ap.get("nao_conectou") and ap.get("pareado_aqui") and ap.get("lugar") == lid]
    pedida = str(o.get("linha") or "")
    linha = next((ap for ap in linhas if ap["id"] == pedida), None)
    if linha is None:
        raise ValueError("esta linha não tem um pareamento velho para refazer")
    _soltar_o_radio(p)
    feito = _esquecer_o_pareamento(lid, str(linha["aparelho"]))
    if not getattr(feito, "deu", False):
        raise RuntimeError(str(getattr(feito, "porque", "") or "o Bluetooth não esqueceu"))
    em_fundo.esquecer("bluez")
    with contextlib.suppress(Exception):
        _tirar_a_linha(p, linha)
    _ligar_a_busca(p, True, lid)
    with contextlib.suppress(Exception):
        _pedir_ao_radio(p, str(linha["aparelho"]), lid)
    _abrir_na_tela(lid)
    return {"armou": True}


@gesto("08-conexoes.html", "parear-o-pedido", grava="radio.mover")
def parear_o_pedido(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    alvo, destino = nome_do_jogador.mac(o.get("alvo")), nome_do_jogador.mac(o.get("destino"))
    pedido = next((x for x in _CENA_NA_TELA.get("pedindo") or ()
                   if x.get("aparelho") == alvo and x.get("lugar") == destino), None)
    if pedido is None:
        raise ValueError("este controle não está mais pedindo para parear aqui")
    feito = _mover(p, _com_dois_pontos(alvo), destino)
    _abrir_na_tela(destino)
    return feito


def _tirar_a_linha(p: Any, ap: dict[str, Any]) -> dict[str, Any]:
    if not ap.get("aparelho"):
        _DISPENSADOS.add(str(ap.get("chave") or ""))
        return {"armou": True}
    resposta = p.resultado("radio.dispensar", aparelho=_com_dois_pontos(ap["aparelho"]))
    if not isinstance(resposta, dict) or resposta.get("status") != "ok":
        status = resposta.get("status") if isinstance(resposta, dict) else ""
        raise RuntimeError(f"a linha não saiu agora ({status or 'sem resposta'})")
    return {"armou": True}


@gesto("08-conexoes.html", "dispensar-linha", grava="radio.dispensar")
def dispensar_linha(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    ap = _linha_na_tela(o)
    if not _tem_x(ap):
        raise ValueError("só a linha «Não Conectou» tem o X")
    return _tirar_a_linha(p, ap)


def _o_adaptador_foi_descrito(ap: dict[str, Any]) -> bool:
    lug = next((lug for lug in _CENA_NA_TELA.get("lugares", ())
                if str(lug.get("id")) == str(ap.get("lugar"))), None)
    return lug is not None and bool(lug.get("sabido", True))


@gesto("08-conexoes.html", "aparelho-menu")
def aparelho_menu(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    ap = _linha_na_tela(o)
    if not _tem_menu(ap):
        raise ValueError("esta linha não tem menu")
    if _pode_esquecer(ap) and not _o_adaptador_foi_descrito(ap):
        raise RuntimeError("esperando o Bluetooth do sistema descrever o adaptador")
    return _so_abre()


@gesto("08-conexoes.html", "confirmar-esquecer", grava="esquecer_o_pareamento")
def confirmar_esquecer(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    ap = _linha_na_tela(o)
    if not _pode_esquecer(ap):
        raise ValueError("esta linha não tem o que esquecer")
    _soltar_o_radio(p)
    aparelho = str(ap.get("aparelho") or ap["id"])
    feito = _esquecer_o_pareamento(str(ap["lugar"]), aparelho)
    if not getattr(feito, "deu", False):
        raise RuntimeError(str(getattr(feito, "porque", "") or "o Bluetooth não esqueceu"))
    em_fundo.esquecer("bluez")


@gesto("08-conexoes.html", "equilibrar-radio")
def equilibrar_radio(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    if _CENA_NA_TELA.get("ocupado"):
        raise RuntimeError(ESPERANDO_CHEGAR)
    if not _CENA_NA_TELA.get("proposta"):
        raise RuntimeError("já está equilibrado")
    return {"armou": True}


def _ligar_a_busca(p: Any, ligada: bool, destino: str, *, palpite: bool = False
                   ) -> dict[str, Any]:
    if ligada:
        _acordar_o_radio()
    parametros: dict[str, Any] = {"ligada": ligada}
    if destino:
        parametros["destino"] = destino
        if palpite:
            parametros["palpite"] = True
        else:
            _dizer_o_destino("", destino)
    resposta = p.resultado("radio.busca.set", **parametros)
    busca = resposta.get("busca") if isinstance(resposta, dict) else None
    status = str(resposta.get("status") or "") if isinstance(resposta, dict) else ""
    if ligada and (palpite or (isinstance(resposta, dict) and resposta.get("depois"))):
        feita = True
    elif ligada:
        feita = isinstance(busca, dict) and (
            not destino
            or nome_do_jogador.mac(busca.get("adaptador")) == nome_do_jogador.mac(destino))
    else:
        feita = busca is None
    if status != "ok" or not feita:
        raise RuntimeError(f"{PROCURAR_RECUSA} ({status or 'sem resposta'})")
    return {"armou": True}


def _soltar_o_radio(p: Any) -> None:
    if _CENA_NA_TELA.get("ocupado"):
        raise RuntimeError(ESPERANDO_CHEGAR)
    if _CENA_NA_TELA.get("procurando") == PROCURAR_LIGADO:
        _ligar_a_busca(p, False, "")


@gesto("08-conexoes.html", "radio-procurar", grava="radio.busca.set")
def radio_procurar(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    if str(o.get("evento") or "click") != "click":
        return None
    agora = str(_CENA_NA_TELA.get("procurando") or TRAVESSAO_DO_PROCURAR)
    if o.get("modo") == "parar":
        return (_so_abre() if agora == TRAVESSAO_DO_PROCURAR else _ligar_a_busca(p, False, ""))
    if agora not in (PROCURAR_LIGADO, PROCURAR_DESLIGADO):
        raise RuntimeError(PROCURAR_RECUSA)
    ligar = agora != PROCURAR_LIGADO
    acordou = ligar and _acordar_o_radio()
    destino = _destino_depois_de_acordar(acordou) if ligar else ""
    feito = _ligar_a_busca(p, ligar, destino,
                           palpite=ligar and destino != _ABERTO.get("escolhido"))
    if ligar:
        _abrir_na_tela(destino)
    return feito


def _so_abre() -> dict[str, Any]:
    return {"armou": True}


@gesto("08-conexoes.html", "cancelar-mudanca")
def cancelar_mudanca(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    return _so_abre()


@gesto("08-conexoes.html", "sugerir-alocacao")
def sugerir_alocacao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    lug = _lugar_na_tela(o)
    proposta = _CENA_NA_TELA.get("proposta") or {}
    if proposta.get("destino") != lug["id"]:
        raise RuntimeError("não há quem funcione melhor aqui agora")
    return _so_abre()


@gesto("08-conexoes.html", "aceitar-sugestao")
def aceitar_sugestao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    return _so_abre()


@gesto("08-conexoes.html", "custo-mic", grava="mic_canal_set_detalhado",
       a_parte=lambda o: fila_do_microfone(str(o.get("alvo") or "")))
def custo_mic(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    uniq = str(o.get("alvo") or "")
    if not uniq or not ctx.por_uniq(uniq):
        raise ValueError("o clique não disse em qual controle")
    _o_mudo_da_aba_02(ctx, {"uniq": uniq, "mudo": "microfone"}, p)


@gesto("08-conexoes.html", "entrada-comecar")
def entrada_comecar(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    _laco().comecar(str(o.get("alvo") or "") or None)
    return {"armou": True}


@gesto("08-conexoes.html", "entrada-face", grava="responder")
def entrada_face(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations import entrada_a_entrada as ee

    face = ee.lugar_do_identificador(str(o.get("valor") or ""), ee.FACES)
    gravacao = _laco().responder(face)
    em_fundo.esquecer("maquina")
    if not gravacao.gravou:
        raise RuntimeError("a entrada não foi gravada")


@gesto("08-conexoes.html", "entrada-pular")
def entrada_pular(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    _laco().pular()
    return {"armou": True}


@gesto("08-conexoes.html", "entrada-levantar")
def entrada_levantar(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    _laco().levantar()
    return {"armou": True}


@gesto("08-conexoes.html", "entrada-nao-alcanco", grava="nao_alcanco")
def entrada_nao_alcanco(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    _laco().nao_alcanco()
    em_fundo.esquecer("maquina")


@gesto("08-conexoes.html", "entrada-parar")
def entrada_parar(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    _laco().parar()
    return {"armou": True}


PONTE = {"chamar_detalhado", "machine_declare", "resultado", "mic_canal_set_detalhado",
         "identity_number_set"}
METODOS = {"controller.target.set", "radio.mover", "radio.ponte.ligar_aqui",
           "radio.busca.set", "radio.dispensar"}


PAGINA = "08-conexoes.html"
PISO_DA_ABA = 59
PROVAS = [
    {"pagina": PAGINA, "gesto": "alvo", "clique": {},
     "chama": [("chamar_detalhado", ["controller.target.set"], {"index": 0})]},
    {"pagina": PAGINA, "gesto": "sala-altura", "clique": {"modo": "acima"},
     "chama": [("machine_declare", [{"mesa": {"altura_da_antena": "acima"}}], {})]},
    {"pagina": PAGINA, "gesto": "sala-visada", "clique": {"modo": ""},
     "chama": [("machine_declare", [{"mesa": {"linha_de_visada": None}}], {})]},
    {"pagina": PAGINA, "gesto": "externo-modo",
     "clique": {"externo": "aa:bb:cc:00:00:01", "valor": "switch"},
     "chama": [("machine_declare",
                [{"controles": {"aabbcc000001": {"modo": "switch"}}}], {})]},
    {"pagina": PAGINA, "gesto": "externo-botoes",
     "clique": {"externo": "aa:bb:cc:00:00:01", "valor": "nintendo"},
     "chama": [("machine_declare",
                [{"controles": {"aabbcc000001": {"botoes": "nintendo"}}}], {})]},
    {"pagina": PAGINA, "gesto": "externo-cor",
     "clique": {"externo": "aa:bb:cc:00:00:01", "valor": "Cosmic Red"},
     "chama": [("machine_declare",
                [{"controles": {"aabbcc000001": {"cor": "Cosmic Red"}}}], {})]},
]

_NO_MAQUINA = "grava no `maquina.json`; o `state_full` não o republica"
_NO_BLUEZ = "grava o `Alias` no BlueZ; o `state_full` não o publica"
_O_MAPA = "grava o desenho do gabinete (`_gravar_o_mapa`); o `state_full` não publica o mapa"

RAZAO_DO_SEM_ECO: dict[str, str] = {
    "sala-altura": _NO_MAQUINA,
    "sala-visada": _NO_MAQUINA,
    "vizinho-o-que-e": _NO_MAQUINA,
    "externo-modo": _NO_MAQUINA,
    "externo-botoes": _NO_MAQUINA,
    "externo-cor": _NO_MAQUINA,
    "receptor-descobrir": "guarda o passo na tela; a banda achada vai ao `maquina.json` no tique "
                          "que fecha a medida, e o `state_full` não a republica",
    "ignorar": "a dispensa de uma ordem vai ao `maquina.json`; o `state_full` não a publica",
    "escolher-aparelho": "primeiro tempo do gesto de dois: guarda o aparelho na mão e "
                         "não chama a ponte",
    "escolher-entrada": _O_MAPA,
    "tirar-daqui": _O_MAPA,
    "nova-entrada": _O_MAPA,
    "nova-extensao": _O_MAPA,
    "nova-face": _O_MAPA,
    "novo-hub": "só abre a pergunta do hub: é estado de tela e não chama a ponte",
    "novo-hub-cancelar": "só fecha a pergunta do hub: é estado de tela e não chama a ponte",
    "novo-hub-gravar": _O_MAPA,
    "adaptador-renomear": _NO_MAQUINA,
    "aparelho-renomear": _NO_BLUEZ,
    "entrada-face": _NO_MAQUINA,
    "entrada-nao-alcanco": _NO_MAQUINA,
    "adaptador-reordenar": "grava a ordem das caixas no `gui_preferences.json`, "
                           "que o daemon não lê",
    "dono-renomear": _NO_BLUEZ,
    "mapear-gravar": "grava a porta da vez no `maquina.json` pelo dono do mapa",
    "mapear-comecar": "só liga o olhar do dono, no processo da interface",
    "mapear-parar": "só desliga o olhar do dono, no processo da interface",
    "confirmar-esquecer": "apaga a chave do pareamento no BlueZ, que o `state_full` "
                          "não publica",
}
SEM_ECO = tuple(RAZAO_DO_SEM_ECO)


_SVG_DO_SELO = (
    '<svg class="gi" viewBox="0 0 24 24" width="15" height="15" fill="none" '
    'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" '
    'aria-hidden="true">{}</svg>')
_TRACOS_DO_SELO = {
    'Mic': (
        '<rect x="9" y="2.2" width="6" height="11" rx="3"/>'
        '<path d="M5 11a7 7 0 0 0 14 0"/><path d="M12 18.2v3.2"/>'
    ),
    'Som': (
        '<path d="M4 9.2v5.6h3.6L13 19V5L7.6 9.2H4z"/>'
        '<path d="M16.6 9.4a3.6 3.6 0 0 1 0 5.2M19.4 6.8a7.4 7.4 0 0 1 0 10.4"/>'
    ),
    'Visto como': (
        '<rect x="3" y="4.5" width="18" height="12" rx="2"/><path d="M8.5 20h7M12 16.5V20"/>'
    ),
    'USB': (
        '<path d="M9 3v5M15 3v5"/><path d="M6.5 8h11v3a5.5 5.5 0 0 1-11 0z"/>'
        '<path d="M12 16.5V21"/>'
    ),
    'BT': (
        '<path d="M12 21v-8"/><circle cx="12" cy="10.5" r="2"/>'
        '<path d="M7.4 5.6a8 8 0 0 0 0 9.8M16.6 5.6a8 8 0 0 1 0 9.8"/>'
    ),
    'bateria': '<rect x="2.5" y="7" width="17" height="10" rx="2"/><path d="M22 10.5v3"/>',
    'Diagnóstico': (
        '<path d="M5 3.5v5.5a5 5 0 0 0 10 0V3.5"/>'
        '<path d="M10 14v1.5a4.5 4.5 0 0 0 9 0V13"/>'
        '<circle cx="19" cy="11" r="2"/>'
    ),
}
ICONES_DO_SELO = {nome: _SVG_DO_SELO.format(tracos) for nome, tracos in _TRACOS_DO_SELO.items()}
TITULO_DA_HAPTICA = "Háptica"
ICONES_DO_SELO[TITULO_DA_HAPTICA] = _SVG_DO_SELO.format('<use href="#rd-vibra"/>')
MODO_NATIVO = "Nativo"
TITULO_DO_MICROFONE = "Microfone"
TITULO_DO_VISTO = "Visto como"
MIC_DESLIGADO = "Desligado por escolha"
MIC_MUDO = "Mudo no controle"
MIC_SEM_PONTE = "Bluetooth sem ponte: a voz não chega"
MIC_CHEGA = "Chega ao computador"
MODO_PELO_HEFESTO = "Pelo Hefesto"


def modo_da_fileira(st: dict[str, Any]) -> str:
    if st.get("native_mode"):
        return MODO_NATIVO
    try:
        from hefesto_dualsense4unix.app.actions.jogar import painel

        from . import a01_jogar

        tela = a01_jogar._estado_da_tela(st)
        chave = (a01_jogar.CHIP_DO_STEAM_INPUT if tela.get("steam-input-aceso")
                 else str(tela.get("modo-aceso") or ""))
        for chip in painel.CHIPS_DA_ESCADA:
            if chip.chave == chave:
                return str(chip.rotulo)
    except Exception:
        pass
    return MODO_PELO_HEFESTO


def itens_do_cartao(c: dict[str, Any], eu: dict[str, Any], st: dict[str, Any],
                    declaracao: Any, modo: str | None = None,
                    ) -> tuple[ItemDoDiagnostico, ItemDoDiagnostico]:
    uniq = str(c.get("uniq") or "")
    via = str(c.get("transport") or "").lower()
    audio_lido = c.get("audio")
    audio: dict[str, Any] = audio_lido if isinstance(audio_lido, dict) else {}

    if not _mic_declarado(declaracao, uniq):
        mic = ItemDoDiagnostico(TITULO_DO_MICROFONE, MIC_DESLIGADO, CERTO_NO_DIAGNOSTICO)
    elif audio.get("mic_mudo") is True:
        mic = ItemDoDiagnostico(TITULO_DO_MICROFONE, MIC_MUDO, A_CONFERIR)
    elif via == "bt" and uniq not in (st.get("pontes_confirmadas") or {}) \
            and not c.get("hz_voz"):
        mic = ItemDoDiagnostico(TITULO_DO_MICROFONE, MIC_SEM_PONTE, AVISO)
    else:
        mic = ItemDoDiagnostico(TITULO_DO_MICROFONE, MIC_CHEGA, CERTO_NO_DIAGNOSTICO)

    modo_lido = modo if modo is not None else modo_da_fileira(st)
    quem = str(eu.get("mascara") or "")
    modo_da_linha = f"Modo de conexão: {modo_lido}"
    visto = (ItemDoDiagnostico(TITULO_DO_VISTO, f"{quem} · {modo_da_linha}", CERTO_NO_DIAGNOSTICO)
             if quem else ItemDoDiagnostico(TITULO_DO_VISTO, modo_da_linha, A_CONFERIR))
    return mic, visto


def html_dos_selos(selos: list[tuple[str, bool, str] | tuple[str, bool, str, str]]) -> str:
    vagas = f"--n:{len(selos)};--p:{int(any(any(numero) for _i, _a, _d, *numero in selos))}"
    return f'<span class="gc-selos" style="{vagas}">' + "".join(
        f'<span class="gc-selo{" on" if aceso else ""}{" com-numero" if any(numero) else ""}'
        f'{" baixa" if icone == "bateria" and _carga(numero) < BATERIA_BAIXA else ""}" '
        f'role="img" aria-label="{html.escape(dica, quote=True)}" '
        f'data-dica="{html.escape(dica, quote=True)}">{_desenho_do_selo(icone, numero)}'
        f'{_numero_do_selo(numero)}</span>'
        for icone, aceso, dica, *numero in selos) + "</span>"


BATERIA_BAIXA = 20
MIOLO_DA_BATERIA = 12.8


def _carga(numero: list[str]) -> int:
    lido = re.fullmatch(r"(\d+)%", numero[0] if numero else "")
    return min(100, int(lido.group(1))) if lido else 100


def _desenho_do_selo(icone: str, numero: list[str]) -> str:
    if icone != "bateria" or not any(numero):
        return ICONES_DO_SELO[icone]
    miolo = (f'<rect class="gc-carga" x="4.6" y="9.1" width="{MIOLO_DA_BATERIA * _carga(numero) / 100:.1f}" '
             'height="5.8" rx=".8" fill="currentColor" stroke="none"/>')
    return _SVG_DO_SELO.format(_TRACOS_DO_SELO["bateria"] + miolo)


def _numero_do_selo(numero: list[str]) -> str:
    return "".join(f'<span class="gc-pct">{html.escape(n)}</span>' for n in numero if n)


def selo_da_bateria(bruto: Any) -> tuple[str, bool, str, str]:
    texto = _texto_da_bateria(bruto)
    lida = bool(texto) and texto != TRAVESSAO_DA_LINHA
    return ("bateria", lida, f"Bateria: {texto}" if lida else "Bateria: sem leitura",
            texto if lida else "")


VIAS_COM_SELO = ("USB", "BT")
TITULO_DO_SOM = "Alto-falante"
SOM_LIGADO = "Ligado"
SOM_MUDO = "Mudo no controle"
SOM_SEM_LEITURA = "Sem leitura"


def fala_da_via(via: str) -> str:
    from hefesto_dualsense4unix.app.actions.home_actions import palavra_do_transporte
    return f"Pelo {palavra_do_transporte(via)}"


def haptica_do_produto(c: dict[str, Any]) -> bool:
    pct = c.get("haptica_pct")
    return c.get("haptica_alcanca") is True and isinstance(pct, int) and not isinstance(pct, bool) and pct > 0


def selos_do_cartao(c: dict[str, Any], eu: dict[str, Any], st: dict[str, Any],
                    declaracao: Any, modo: str | None = None, haptica: bool | None = None) -> str:
    via = str(c.get("transport") or eu.get("via") or "").upper()
    mic, visto = itens_do_cartao(c, eu, st, declaracao, modo)
    fala = c.get("speaker")
    som = (SOM_SEM_LEITURA if not isinstance(fala, dict)
           else SOM_MUDO if fala.get("muted") else SOM_LIGADO)
    selos: list[tuple[str, bool, str] | tuple[str, bool, str, str]] = (
        [(via, True, fala_da_via(via))] if via in VIAS_COM_SELO else [])
    selos += [
        selo_da_bateria(c.get("battery_pct")),
        ("Mic", mic.texto == MIC_CHEGA, f"{mic.titulo}: {mic.texto[:1].lower()}{mic.texto[1:]}"),
        ("Som", som == SOM_LIGADO, f"{TITULO_DO_SOM}: {som[:1].lower()}{som[1:]}"),
        *([(TITULO_DA_HAPTICA, True, f"{TITULO_DA_HAPTICA}: ligada")] if haptica or haptica_do_produto(c) else []),
        (TITULO_DO_VISTO, visto.estado == CERTO_NO_DIAGNOSTICO, f"{visto.titulo}: {visto.texto}"),
    ]
    return html_dos_selos(selos)


TRAVESSAO_DA_LINHA = "—"


_SO_O_NUMERO = re.compile(r"\s*p\s*\d+\s*", re.IGNORECASE)


@gesto("08-conexoes.html", "dono-renomear", grava="escrever_propriedade")
def dono_renomear(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    uniq = _uniq(o)
    if not uniq:
        raise ValueError("dono-renomear: o clique não disse em qual controle")
    novo = nome_dado(str(o.get("valor") or ""))
    mesa = getattr(ctx, "mesa", None) or ()
    eu: dict[str, Any] = next((m for m in mesa if str(m.get("uniq") or "") == uniq), {})
    if _SO_O_NUMERO.fullmatch(novo) or novo == nome_sem_dono(eu.get("nome")):
        novo = ""
    if novo == nome_do_jogador.nomes_dos_donos().get(nome_do_jogador.mac(uniq), ""):
        return dict(NADA_A_GRAVAR)
    endereco = _so_hex(uniq)
    if len(endereco) != 12:
        raise RuntimeError(_sem_endereco())
    endereco = ":".join(endereco[i:i + 2] for i in range(0, 12, 2)).upper()
    _dar_o_nome_ao_controle(endereco, novo)
    return None


MAPEAR_DIZ = {
    "parado": "Conecte o DualSense por USB numa entrada do computador.",
    "esperando": "Conecte o DualSense por USB numa entrada do computador.",
    "porta": "Conecte um DualSense em cada entrada USB do seu dispositivo.",
    "procurando": "Procurando…",
}


def _o_mapa() -> Any:
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations import entrada_a_entrada as ee

    return ee.o_mapa()


def _ler_o_censo_agora() -> Any:
    global _CENSO
    try:
        perfil._com_o_src()
        from hefesto_dualsense4unix.integrations.censo_do_barramento import (
            ler_o_barramento,
        )

        _CENSO = ler_o_barramento()
    except Exception:
        return None
    return _CENSO


def html_da_porta_medida(porta: dict[str, Any] | None) -> str:
    if not porta:
        return '<i class="nada"></i>'
    fatos = [("Entrada", str(porta.get("rotulo") or ""))]
    if porta.get("usb"):
        fatos.append(("Velocidade", f"USB {porta['usb']}"))
    fatos.append(("Ligação", f"Num hub ({porta.get('hub_produto') or 'hub'})"
                  if porta.get("hub") else "Direto no computador"))
    storm = porta.get("storm")
    if isinstance(storm, int) and not isinstance(storm, bool):
        fatos.append(("Quedas", "Nenhuma em 7 dias" if storm == 0
                      else f"{storm} {'queda' if storm == 1 else 'quedas'} em 7 dias"))
    if porta.get("lugar_no_gabinete"):
        fatos.append(("Onde fica", str(porta["lugar_no_gabinete"])))
    pares = "".join(f"<dt>{html.escape(k)}</dt><dd>{html.escape(v)}</dd>" for k, v in fatos if v)
    return f'<dl class="mp-fatos">{pares}</dl>'


def _mapeadas(portas: Any) -> list[dict[str, Any]]:
    return [p for p in (portas or []) if isinstance(p, dict) and p.get("numero")]


def html_das_entradas_mapeadas(portas: Any) -> str:
    mapeadas = _mapeadas(portas)
    if not mapeadas:
        return '<li class="vazio">Nenhuma ainda.</li>'
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations.entrada_a_entrada import rotulo_do_numero

    casas = []
    for porta in mapeadas:
        numero = str(porta["numero"])
        dica = " · ".join(x for x in (str(porta.get("nome") or ""), rotulo_do_numero(numero) or "",
                                      str(porta.get("lugar_no_gabinete") or "")) if x)
        casas.append(f'<li data-dica="{html.escape(dica, quote=True)}">{html.escape(numero)}</li>')
    return "".join(casas)


def conta_das_mapeadas(portas: Any) -> str:
    quantas = len(_mapeadas(portas))
    if not quantas:
        return ""
    return f"{quantas} {'entrada mapeada' if quantas == 1 else 'entradas mapeadas'}."


def campos_do_mapear(foto: dict[str, Any] | None = None) -> dict[str, str]:
    if foto is None:
        try:
            foto = _o_mapa().foto_sem_esperar()
        except Exception:
            foto = {"estado": "parado"}
    procurando = bool(foto.get("procurando"))
    estado = str(foto.get("estado") or "parado")
    portas = foto.get("portas")
    return {
        "mapear-diz": MAPEAR_DIZ.get("procurando" if procurando else estado,
                                     MAPEAR_DIZ["parado"]),
        "mapear-estado": "esperando" if procurando else estado,
        "mapear-porta": html_da_porta_medida(None if procurando else foto.get("porta")),
        "mapear-lista": (_monta().NADA_A_DIZER if procurando and portas is None
                         else html_das_entradas_mapeadas(portas)),
        "mapear-conta": conta_das_mapeadas(portas),
    }


@gesto("08-conexoes.html", "mapear-comecar")
def mapear_comecar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    global _LOGICA
    _LOGICA = None
    _o_mapa().abrir()


def _o_lugar_pedido(identificador: str) -> str:
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations import entrada_a_entrada as ee

    return ee.lugar_do_identificador(identificador, ee.LUGARES_DA_PORTA)


@gesto("08-conexoes.html", "mapear-gravar",
       grava="a porta da vez no mapa das portas do maquina.json, pelo dono do mapa")
def mapear_gravar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    global _LOGICA
    forma_lida = o.get("forma")
    forma: dict[str, Any] = forma_lida if isinstance(forma_lida, dict) else {}
    nome = str(forma.get("nome") or "").strip() or None
    pedido = str(forma.get("lugar") or "").strip()
    lugar = _o_lugar_pedido(pedido) if pedido else None
    _o_mapa().gravar(nome=nome, lugar=lugar)
    _LOGICA = None
    _reler_a_declaracao()


@gesto("08-conexoes.html", "mapear-parar")
def mapear_parar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    _o_mapa().parar()


def _selo_da_declaracao() -> tuple[int, int, int] | None:
    try:
        perfil._com_o_src()
        from hefesto_dualsense4unix.utils.maquina import caminho_da_maquina

        st = caminho_da_maquina().stat()
    except Exception:
        return None
    return (st.st_ino, st.st_mtime_ns, st.st_size)


_SELO_DA_DECLARACAO: tuple[int, int, int] | None = None

TITULO_DO_TESTE = "Testar o controle"
DICA_DO_TESTE = "Solte os analógicos e aperte cada botão"
SEGUNDOS_DO_REPOUSO = 3.0
SEGUNDOS_DE_CADA_MOTOR = 0.6
FORCA_DO_TESTE_DOS_MOTORES = 200
FIRMWARE_DO_ENSAIO = 0x0356
DICA_DO_DESVIO = "Parado, ele deveria marcar perto de zero"
DICA_DOS_BOTOES = "Os vistos acendem no desenho"
DICA_DA_ZONA_MORTA = "Grava a zona morta só neste controle"
DICA_DOS_MOTORES = "Vibra o esquerdo e depois o direito"
DICA_DA_FICHA = "Copia o resultado, sem a identidade do controle"
PREFIXO_DO_TESTE = "tc-"
CAMPOS_DO_TESTE = ("teste-quem", "teste-lista", "teste-brilho", "teste-desenho")
COR_DO_VISTO = "{fill:var(--purple) !important}"
COR_DO_GLIFO_VISTO = "{color:var(--purple) !important}"
PECA_DO_BOTAO_DO_TESTE = {"l2_btn": "l2", "r2_btn": "r2", "create": "share", "l3": "stick_l",
                          "r3": "stick_r"}


@_dataclasses.dataclass
class _Medida:
    uniq: str
    desde: float
    repouso_e: list[tuple[int, int]] = _dataclasses.field(default_factory=list)
    repouso_d: list[tuple[int, int]] = _dataclasses.field(default_factory=list)
    l2: list[int] = _dataclasses.field(default_factory=list)
    r2: list[int] = _dataclasses.field(default_factory=list)
    apertos: list[frozenset[str]] = _dataclasses.field(default_factory=list)
    dedos: int | None = None
    leu: bool = False


_TESTE: _Medida | None = None
_TRAVA_DO_TESTE = threading.Lock()


def comecar_o_teste(uniq: str, agora: float | None = None) -> None:
    global _TESTE
    with _TRAVA_DO_TESTE:
        _TESTE = _Medida(uniq=uniq, desde=time.monotonic() if agora is None else agora)


def acumular_o_teste(entrada: dict[str, Any], agora: float) -> None:
    with _TRAVA_DO_TESTE:
        _acumular(_TESTE, entrada, agora)


def _acumular(m: _Medida | None, entrada: dict[str, Any], agora: float) -> None:
    from hefesto_dualsense4unix.interface.cartao_do_controle import dedos_do_inputs

    if m is None or str(entrada.get("uniq") or "") != m.uniq:
        return
    lido = entrada.get("inputs")
    if not isinstance(lido, dict):
        return
    eixos = [v for k in ("lx", "ly", "rx", "ry", "l2_raw", "r2_raw")
             if isinstance(v := lido.get(k), int) and not isinstance(v, bool)]
    if len(eixos) != 6:
        return
    m.leu = True
    if agora - m.desde <= SEGUNDOS_DO_REPOUSO:
        m.repouso_e.append((eixos[0], eixos[1]))
        m.repouso_d.append((eixos[2], eixos[3]))
    m.l2.append(eixos[4])
    m.r2.append(eixos[5])
    m.apertos.append(frozenset(str(b) for b in lido.get("buttons") or ()))
    dedos = dedos_do_inputs(lido)
    if dedos is not None:
        m.dedos = max(m.dedos or 0, len(dedos))


@_dataclasses.dataclass(frozen=True)
class LinhaDoTeste:
    rotulo: str
    valor: str
    certo: bool = False
    aviso: bool = False
    dica: str = ""
    gesto: str = ""
    botao: str = ""


@_dataclasses.dataclass(frozen=True)
class FichaDoTeste:
    nome: str
    linhas: tuple[LinhaDoTeste, ...]
    zona_morta: int | None
    vistos: frozenset[str]


def _desvio_da_medida(amostras: list[tuple[int, int]], m: _Medida, agora: float) -> float | None:
    from hefesto_dualsense4unix.core import curva_do_analogico as curva

    if agora - m.desde < SEGUNDOS_DO_REPOUSO:
        return None
    return curva.desvio_do_repouso(amostras)


def ficha_do_teste(m: _Medida | None, entrada: dict[str, Any], nome: str, agora: float,
                   zona_atual: int = 0) -> FichaDoTeste:
    from hefesto_dualsense4unix.core import curva_do_analogico as curva

    nada = TRAVESSAO_DA_LINHA
    leu = m is not None and m.leu
    desvios = ((_desvio_da_medida(m.repouso_e, m, agora), _desvio_da_medida(m.repouso_d, m, agora))
               if m is not None and leu else (None, None))
    propostas = [curva.proposta_de_zona_morta(d) for d in desvios]
    zona = max((z for z in propostas if z is not None), default=None)
    if zona is not None and zona <= zona_atual:
        zona = None

    def analogico(rotulo: str, desvio: float | None, proposta: int | None) -> LinhaDoTeste:
        if desvio is None:
            return LinhaDoTeste(rotulo, nada)
        return LinhaDoTeste(rotulo, f"Desvio de {round(desvio)}%", certo=proposta is None,
                            aviso=proposta is not None,
                            dica=DICA_DO_DESVIO if proposta is not None else "")

    linhas = [analogico("Analógico esquerdo", desvios[0], propostas[0])]
    if zona is not None:
        linhas.append(LinhaDoTeste("", f"Usar zona morta de {zona}%", gesto="teste-zona-morta",
                                   dica=DICA_DA_ZONA_MORTA))
    linhas.append(analogico("Analógico direito", desvios[1], propostas[1]))
    vistos: frozenset[str] = frozenset()
    if m is not None and leu:
        l2, r2 = curva.curso_do_gatilho(m.l2), curva.curso_do_gatilho(m.r2)
        no_fim = l2 == r2 == curva.GATILHO_NO_FIM
        linhas.append(LinhaDoTeste("Gatilhos", f"L2 {l2} · R2 {r2}", certo=no_fim))
        quantos, total = curva.botoes_vistos(m.apertos)
        vistos = frozenset(b for a in m.apertos for b in a if b in curva.BOTOES_DO_TESTE)
        linhas.append(LinhaDoTeste("Botões", f"{quantos} de {total}", certo=quantos == total,
                                   dica=DICA_DOS_BOTOES))
    else:
        linhas.append(LinhaDoTeste("Gatilhos", nada))
        linhas.append(LinhaDoTeste("Botões", nada, dica=DICA_DOS_BOTOES))
    dois = m is not None and (m.dedos or 0) >= 2
    linhas.append(LinhaDoTeste("Touchpad", "Dois dedos" if dois else nada, certo=dois))
    linhas.append(LinhaDoTeste("Motores", "", gesto="teste-motores", botao="Vibrar",
                               dica=DICA_DOS_MOTORES))
    bateria = entrada.get("battery_pct")
    linhas.append(LinhaDoTeste(
        "Bateria", f"{int(bateria)}%" if isinstance(bateria, int)
        and not isinstance(bateria, bool) else nada))
    versao = entrada.get("firmware")
    if isinstance(versao, int) and not isinstance(versao, bool):
        linhas.append(LinhaDoTeste("Firmware", f"0x{versao:04x}"))
    else:
        linhas.append(LinhaDoTeste("Firmware", nada))
    return FichaDoTeste(nome=nome, linhas=tuple(linhas), zona_morta=zona, vistos=vistos)


def texto_da_ficha(ficha: FichaDoTeste) -> str:
    corpo = [f"{ln.rotulo}: {ln.valor}" for ln in ficha.linhas if ln.rotulo and ln.valor]
    return "\n".join([f"{TITULO_DO_TESTE} · {ficha.nome}", *corpo])


def html_da_ficha(ficha: FichaDoTeste) -> str:
    partes: list[str] = []
    aberta = False
    for ln in ficha.linhas:
        if ln.gesto == "teste-zona-morta":
            if aberta:
                partes.append("</div>")
                aberta = False
            partes.append(
                '<button type="button" class="btn verde" data-gesto="teste-zona-morta" '
                f'data-dica="{_x(ln.dica)}" style="height:28px;font-size:var(--letra-1)">'
                f"{_x(ln.valor)}</button>")
            continue
        if not aberta:
            partes.append('<div class="gc-resumo">')
            aberta = True
        dica = f' data-dica="{_x(ln.dica)}"' if ln.dica else ""
        classe = "est warn" if ln.aviso else "est"
        if ln.botao:
            miolo = (f'<button type="button" class="btn" data-gesto="{ln.gesto}"{dica} '
                     'style="margin-left:auto;height:20px;padding:0 12px;font-size:var(--letra-1)">'
                     f"{_x(ln.botao)}</button>")
            dica = ""
        else:
            certo = ' <i class="certo">✓</i>' if ln.certo else ""
            miolo = f" <b>{_x(ln.valor)}</b>{certo}"
        partes.append(f'<span class="gc-est"{dica}><span class="{classe}">{_x(ln.rotulo)}'
                      f"{miolo}</span></span>")
    if aberta:
        partes.append("</div>")
    return "".join(partes)


def css_dos_vistos(vistos: frozenset[str]) -> str:
    from hefesto_dualsense4unix.core.curva_do_analogico import BOTOES_DO_TESTE

    pecas = [PECA_DO_BOTAO_DO_TESTE.get(b, b) for b in BOTOES_DO_TESTE if b in vistos]
    if not pecas:
        return ""
    brilho = [s for p in pecas for s in onde_a_peca_acende("#testar-controle", PREFIXO_DO_TESTE, p)]
    return (",".join(brilho) + _BRILHO_DO_DESTINO.format()
            + pintura_dos_vistos("#testar-controle", PREFIXO_DO_TESTE, pecas))


def pintura_dos_vistos(raiz: str, prefixo: str, pecas: list[str]) -> str:
    pintadas = [p for p in pecas if p not in PECAS_SO_DE_ALVO]
    cor = (",".join(f"{raiz} #{prefixo}{p} .peca" for p in pintadas)
           + COR_DO_VISTO) if pintadas else ""
    glifos = [f"{raiz} #{prefixo}glifo-{p}" for p in pecas if p in PECAS_SO_DE_ALVO]
    return cor + ((",".join(glifos) + COR_DO_GLIFO_VISTO) if glifos else "")


def _quem_se_testa(ctx: Contexto) -> list[tuple[str, str, dict[str, Any]]]:
    quem: list[tuple[str, str, dict[str, Any]]] = []
    for m in ctx.mesa:
        uniq = str(m.get("uniq") or "")
        chave = _so_hex(uniq).lower()
        entrada = ctx.por_uniq(uniq)
        if _CHAVE_DE_CONTROLE.match(chave) and entrada and all(k != chave for k, _, _ in quem):
            quem.append((chave, _nome_de_quem_recebe(m), entrada))
    return quem


def _nome_para_fora(ctx: Contexto, uniq: str) -> str:
    entrada = ctx.por_uniq(uniq)
    return jogador_e_nome(entrada, modelo_de(entrada, ctx.mesa))


def _zona_morta_de_agora(ctx: Contexto, uniq: str) -> int:
    from hefesto_dualsense4unix.profiles import o_padrao_do_computador as opc

    vale = perfil.ativo_que_vale(ctx.state.get("active_profile"))
    zona = (vale.get("analogicos") or {}).get("zona_morta")
    quem = opc.chave(uniq)
    for original, dele in (vale.get("controllers") or {}).items():
        if quem is not None and opc.chave(original) == quem:
            zona = ((dele or {}).get("analogicos") or {}).get("zona_morta", zona)
    return int(zona) if isinstance(zona, int) and not isinstance(zona, bool) else 0


def campos_do_teste(ctx: Contexto, agora: float | None = None) -> dict[str, str]:
    agora = time.monotonic() if agora is None else agora
    quem = _quem_se_testa(ctx)
    m = _TESTE
    escolhido = next(((k, n, e) for k, n, e in quem
                      if m is not None and _so_hex(m.uniq).lower() == k), None)
    if escolhido is not None:
        acumular_o_teste(escolhido[2], agora)
        m = _TESTE
    opcoes = "".join(
        f'<option value="{_x(k)}"{" selected" if escolhido and k == escolhido[0] else ""}>'
        f"{_x(n)}</option>" for k, n, _ in quem)
    if escolhido is None:
        ficha = ficha_do_teste(None, {}, "", agora)
    else:
        uniq = str(escolhido[2].get("uniq") or "")
        ficha = ficha_do_teste(m, escolhido[2], escolhido[1], agora,
                               _zona_morta_de_agora(ctx, uniq))
    cor = ""
    if escolhido is not None:
        eu = next((x for x in ctx.mesa if _so_hex(str(x.get("uniq") or "")).lower()
                   == escolhido[0]), {})
        cor = colorway_do_controle(eu) if eu else ""
    return {"teste-quem": opcoes, "teste-lista": html_da_ficha(ficha),
            "teste-brilho": css_dos_vistos(ficha.vistos), "teste-desenho": cor}


def medida_do_ensaio() -> tuple[_Medida, dict[str, Any]]:
    from hefesto_dualsense4unix.core import curva_do_analogico as curva

    apertos = [frozenset(curva.BOTOES_DO_TESTE[:12])]
    m = _Medida(uniq="", desde=0.0, repouso_e=[(curva.CENTRO + 7, curva.CENTRO)] * 30,
                repouso_d=[(curva.CENTRO + 1, curva.CENTRO)] * 30, l2=[255], r2=[255],
                apertos=apertos, dedos=2, leu=True)
    return m, {"battery_pct": 64, "firmware": FIRMWARE_DO_ENSAIO}


def desenho_do_teste(desenho_do_acionador: str) -> str:
    sem_gesto = desenho_do_acionador.replace(
        ' data-gesto="acionador-botao" data-hef-forma="acionador"', "")
    trocado = re.sub(r'(\sid="|#)ac-', lambda m: m.group(1) + PREFIXO_DO_TESTE, sem_gesto)
    trocado = trocado.replace('data-campo="acionador-desenho"', 'data-campo="teste-desenho"')
    return " ".join(linha.strip() for linha in trocado.splitlines() if linha.strip())


def html_do_teste(cena: dict[str, Any], desenho_do_acionador: str) -> str:
    desenho = desenho_do_teste(desenho_do_acionador)
    opcoes = _quem_recebe(cena)
    m, entrada = medida_do_ensaio()
    ficha = ficha_do_teste(m, entrada, opcoes[0][1] if opcoes else "", SEGUNDOS_DO_REPOUSO)
    quem = "".join(f'<option value="{_x(k)}"{" selected" if i == 0 else ""}>{_x(n)}</option>'
                   for i, (k, n) in enumerate(opcoes))
    return (
        '<div class="tela-nova" id="testar-controle">'
        '<div class="tn-cx ac-cx" role="dialog" aria-modal="true" '
        f'aria-label="{TITULO_DO_TESTE}">'
        f'<div class="tn-topo"><span class="tn-tit">{TITULO_DO_TESTE}</span>'
        '<select class="ac-quem" aria-label="Qual controle" data-gesto="teste-quem" '
        f'data-campo="teste-quem" data-hef-alvo="html">{quem}</select>'
        '<a class="tn-x" href="#" data-dica="Fechar">\u00d7</a></div>'
        '<div class="tn-corpo ac-corpo">'
        '<div class="ac-lista" style="flex-basis:330px;gap:6px">'
        f'<div class="ac-dica">{DICA_DO_TESTE}</div>'
        '<div class="tc-linhas" data-campo="teste-lista" data-hef-alvo="html" '
        'style="display:flex;flex-direction:column;gap:6px">'
        f"{html_da_ficha(ficha)}</div>"
        '<button type="button" class="btn ac-mais" data-gesto="teste-copiar" '
        f'data-dica="{DICA_DA_FICHA}">Copiar a ficha</button></div>'
        f'<div class="ac-desenho">{desenho}</div></div>'
        '<div class="tn-rod"><a class="btn" href="#">Fechar</a>'
        '<button type="button" class="btn roxo" data-gesto="teste-de-novo">Medir de novo'
        "</button></div>"
        '<style data-campo="teste-brilho" data-hef-alvo="html">'
        f"{css_dos_vistos(ficha.vistos)}</style>"
        "</div></div>")


def _dormir_no_teste(segundos: float) -> None:
    time.sleep(segundos)


def _uniq_do_teste(ctx: Contexto) -> str:
    m = _TESTE
    if m is None or not ctx.por_uniq(m.uniq):
        raise RuntimeError("escolha um controle ligado no topo da janela")
    return m.uniq


def _o_controle_escolhido(ctx: Contexto, chave: str) -> str:
    alvo = _so_hex(chave).lower()
    for c in ctx.conectados:
        uniq = str(c.get("uniq") or "")
        if uniq and _so_hex(uniq).lower() == alvo:
            return uniq
    raise ValueError(f"teste: {chave!r} não é um controle ligado")


@gesto("08-conexoes.html", "testar-controle")
def testar_controle(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    m = _DIAGNOSTICO
    uniq = _uniq(o) or (m.uniq if m is not None and ctx.por_uniq(m.uniq) else "")
    if not uniq:
        raise ValueError("testar-controle: o clique não disse em qual controle")
    comecar_o_teste(uniq)


@gesto("08-conexoes.html", "teste-quem")
def teste_quem(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    comecar_o_teste(_o_controle_escolhido(ctx, str(o.get("valor") or "")))


@gesto("08-conexoes.html", "teste-de-novo")
def teste_de_novo(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    comecar_o_teste(_uniq_do_teste(ctx))


@gesto("08-conexoes.html", "teste-zona-morta", grava="perfil.analogicos.set")
def teste_zona_morta(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    uniq = _uniq_do_teste(ctx)
    ficha = ficha_do_teste(_TESTE, ctx.por_uniq(uniq), "", time.monotonic(),
                           _zona_morta_de_agora(ctx, uniq))
    if ficha.zona_morta is None:
        raise RuntimeError("o desvio medido não pede zona morta")
    corpo = p.resultado("perfil.analogicos.set", zona_morta=ficha.zona_morta, uniq=uniq)
    if not isinstance(corpo, dict):
        raise RuntimeError("o Hefesto não respondeu; nada foi guardado")
    if corpo.get("status") != "ok":
        raise RuntimeError(str(corpo.get("motivo") or f"o Hefesto recusou: {corpo.get('status')}"))


@gesto("08-conexoes.html", "teste-motores")
def teste_motores(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    _vibrar_os_dois(_uniq_do_teste(ctx), p)


def _vibrar_os_dois(uniq: str, p: Any) -> None:
    from hefesto_dualsense4unix.app.ipc_bridge import erro_sem_resposta

    forca = FORCA_DO_TESTE_DOS_MOTORES
    try:
        for fraco, forte in ((0, forca), (forca, 0)):
            ok, motivo = _resposta(p.rumble_set_checked(fraco, forte, uniq=uniq))
            if not ok:
                raise erro_sem_resposta(motivo)
            _dormir_no_teste(SEGUNDOS_DE_CADA_MOTOR)
    finally:
        p.rumble_stop_checked(uniq=uniq)
        p.rumble_passthrough(True, uniq=uniq)


@gesto("08-conexoes.html", "teste-copiar", grava="põe a ficha do teste na área de transferência")
def teste_copiar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    from hefesto_dualsense4unix.core import formas_do_endereco as _formas
    from hefesto_dualsense4unix.utils import area_de_transferencia

    uniq = _uniq_do_teste(ctx)
    ficha = ficha_do_teste(_TESTE, ctx.por_uniq(uniq), _nome_para_fora(ctx, uniq),
                           time.monotonic(), _zona_morta_de_agora(ctx, uniq))
    texto = _formas.mascarar(texto_da_ficha(ficha), [uniq])
    if not area_de_transferencia.por(texto):
        raise RuntimeError("Não consegui usar a área de transferência.")


TITULO_DO_DIAGNOSTICO = "Diagnóstico"
CAMPOS_DO_DIAGNOSTICO = ("diagnostico-quem", "diagnostico-lista")
AVISO = "aviso"
CERTO_NO_DIAGNOSTICO = "certo"
A_CONFERIR = "conferir"
GRUPOS_DO_DIAGNOSTICO = ((CERTO_NO_DIAGNOSTICO, "Tudo certo"), (A_CONFERIR, "Para conferir"))
PROCURANDO = "Procurando: deixe os analógicos soltos"
NADA_PEDE_ATENCAO = "Nada pede atenção"
SEM_CONTROLE_NO_DIAGNOSTICO = "Escolha um controle ligado no topo"
DESVIO_QUE_ANDA_SOZINHO = "o personagem anda sozinho em alguns jogos"
DICA_DO_CORRIGIR = "Grava a zona morta que cobre o desvio, só neste controle"
DICA_DO_COPIAR_O_DIAGNOSTICO = "Copia o resultado, sem a identidade do controle"
_TRACOS_DO_DIAGNOSTICO = {
    AVISO: '<path d="M12 3.2 2.4 20.4h19.2L12 3.2z"/><path d="M12 10v4.6M12 18v.01"/>',
    CERTO_NO_DIAGNOSTICO: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
    A_CONFERIR: '<circle cx="12" cy="12" r="8"/><path d="M12 8v4.5M12 16v.01"/>',
}
ICONES_DO_DIAGNOSTICO = {k: _SVG_DO_SELO.format(v) for k, v in _TRACOS_DO_DIAGNOSTICO.items()}


@_dataclasses.dataclass(frozen=True)
class ItemDoDiagnostico:
    titulo: str
    texto: str
    estado: str
    gesto: str = ""
    botao: str = ""
    dica: str = ""


@_dataclasses.dataclass(frozen=True)
class FichaDoDiagnostico:
    nome: str
    itens: tuple[ItemDoDiagnostico, ...]
    zona_morta: int | None
    procurando: bool

    @property
    def avisos(self) -> tuple[ItemDoDiagnostico, ...]:
        return tuple(i for i in self.itens if i.estado == AVISO)


_DIAGNOSTICO: _Medida | None = None


def comecar_o_diagnostico(uniq: str, agora: float | None = None) -> None:
    global _DIAGNOSTICO
    with _TRAVA_DO_TESTE:
        _DIAGNOSTICO = _Medida(uniq=uniq, desde=time.monotonic() if agora is None else agora)


def acumular_o_diagnostico(entrada: dict[str, Any], agora: float) -> None:
    with _TRAVA_DO_TESTE:
        _acumular(_DIAGNOSTICO, entrada, agora)


def _item_do_firmware(entrada: dict[str, Any]) -> ItemDoDiagnostico:
    versao = entrada.get("firmware")
    if not isinstance(versao, int) or isinstance(versao, bool):
        return ItemDoDiagnostico("Firmware", "Não lido neste controle", A_CONFERIR)
    return ItemDoDiagnostico("Firmware", f"0x{versao:04x}", CERTO_NO_DIAGNOSTICO)


def _itens_dos_analogicos(m: _Medida | None, agora: float,
                          zona_atual: int) -> tuple[list[ItemDoDiagnostico], int | None, bool]:
    from hefesto_dualsense4unix.core import curva_do_analogico as curva

    if m is None or not m.leu:
        return ([ItemDoDiagnostico("Analógicos e gatilhos", "Sem leitura deste controle",
                                   A_CONFERIR)], None, m is not None)
    procurando = agora - m.desde < SEGUNDOS_DO_REPOUSO
    lados = (("Analógico esquerdo", m.repouso_e), ("Analógico direito", m.repouso_d))
    itens: list[ItemDoDiagnostico] = []
    certos: list[tuple[str, float]] = []
    zonas: list[int] = []
    for titulo, amostras in lados:
        desvio = _desvio_da_medida(amostras, m, agora)
        if desvio is None:
            itens.append(ItemDoDiagnostico(titulo, PROCURANDO, A_CONFERIR))
            continue
        proposta = curva.proposta_de_zona_morta(desvio)
        if proposta is not None and proposta > zona_atual:
            zonas.append(proposta)
            itens.append(ItemDoDiagnostico(
                titulo, f"Parado, marca {round(desvio)}% de desvio: {DESVIO_QUE_ANDA_SOZINHO}",
                AVISO, gesto="diagnostico-corrigir", botao="Corrigir", dica=DICA_DO_CORRIGIR))
        else:
            certos.append((titulo, desvio))
    no_fim = (curva.curso_do_gatilho(m.l2) == curva.curso_do_gatilho(m.r2)
              == curva.GATILHO_NO_FIM)
    partes = [f"Desvio de {' e '.join(f'{round(d)}%' for _, d in certos)}"] if certos else []
    if len(certos) == 2:
        titulo = "Analógicos"
    elif certos:
        titulo = certos[0][0]
    else:
        titulo = ""
    if no_fim:
        titulo = f"{titulo} e gatilhos" if titulo else "Gatilhos"
        partes.append("L2 e R2 vão até o fim")
    else:
        itens.append(ItemDoDiagnostico("Gatilhos", "Aperte L2 e R2 até o fim para medir",
                                       A_CONFERIR))
    if titulo:
        itens.append(ItemDoDiagnostico(titulo, "; ".join(partes), CERTO_NO_DIAGNOSTICO))
    return itens, max(zonas, default=None), procurando


def _item_da_bateria(entrada: dict[str, Any]) -> ItemDoDiagnostico:
    from hefesto_dualsense4unix.profiles.efeitos_de_luz import bateria_acabando

    pct = entrada.get("battery_pct")
    if not isinstance(pct, int) or isinstance(pct, bool):
        return ItemDoDiagnostico("Bateria", "Sem leitura ainda", A_CONFERIR)
    estado = entrada.get("battery_state")
    if bateria_acabando(pct, estado):
        return ItemDoDiagnostico("Bateria", f"{pct}%: carregue logo", AVISO)
    carga = {"carregando": ", carregando", "cheio": ", cheia"}.get(str(estado or ""), "")
    return ItemDoDiagnostico("Bateria", f"{pct}%{carga}", CERTO_NO_DIAGNOSTICO)


def _item_da_conexao(entrada: dict[str, Any]) -> ItemDoDiagnostico:
    from hefesto_dualsense4unix.integrations.radio_da_mesa import (
        NIVEL_ENGASGA,
        nivel_do_movimento,
    )

    via = {"usb": "USB", "bt": "Bluetooth"}.get(str(entrada.get("transport") or "").lower())
    if via is None:
        return ItemDoDiagnostico("Conexão", "Sem leitura ainda", A_CONFERIR)
    hz = entrada.get("hz_movimento")
    if isinstance(hz, bool) or not isinstance(hz, int | float):
        return ItemDoDiagnostico("Conexão", via, CERTO_NO_DIAGNOSTICO)
    texto = f"{via}, {round(hz)} leituras por segundo"
    if nivel_do_movimento(hz) == NIVEL_ENGASGA:
        return ItemDoDiagnostico("Conexão", f"{texto}: o movimento engasga", AVISO)
    return ItemDoDiagnostico("Conexão", texto, CERTO_NO_DIAGNOSTICO)


def _itens_da_saida(entrada: dict[str, Any]) -> list[ItemDoDiagnostico]:
    itens: list[ItemDoDiagnostico] = []
    chegam: list[str] = []
    alcanca = entrada.get("haptica_alcanca")
    if alcanca is False:
        itens.append(ItemDoDiagnostico(
            "Háptica", "Bluetooth sem ponte, no modo nativo: a háptica não chega", AVISO))
    elif alcanca is True:
        chegam.append("háptica")
    if entrada.get("lightbar_disputada") is True:
        itens.append(ItemDoDiagnostico("Luz", "Outro programa também pinta a luz", AVISO))
    elif isinstance(entrada.get("lightbar_rgb"), list | tuple):
        chegam.append("luz")
    fala = entrada.get("speaker")
    if isinstance(fala, dict) and fala.get("muted"):
        itens.append(ItemDoDiagnostico("Som", "Mudo no controle", A_CONFERIR))
    elif isinstance(fala, dict):
        chegam.append("som")
    if chegam:
        nomes = chegam[0] if len(chegam) == 1 else f"{', '.join(chegam[:-1])} e {chegam[-1]}"
        itens.append(ItemDoDiagnostico(nomes[:1].upper() + nomes[1:],
                                       "Chegam ao controle" if len(chegam) > 1
                                       else "Chega ao controle", CERTO_NO_DIAGNOSTICO))
    itens.append(ItemDoDiagnostico("Motores", DICA_DOS_MOTORES, A_CONFERIR,
                                   gesto="diagnostico-motores", botao="Vibrar"))
    return itens


def ficha_do_diagnostico(m: _Medida | None, entrada: dict[str, Any], nome: str, agora: float,
                         zona_atual: int = 0,
                         do_cartao: tuple[ItemDoDiagnostico, ...] = ()) -> FichaDoDiagnostico:
    analogicos, zona, procurando = _itens_dos_analogicos(m, agora, zona_atual)
    itens = [_item_do_firmware(entrada), *analogicos,
             _item_da_bateria(entrada), _item_da_conexao(entrada), *_itens_da_saida(entrada),
             *do_cartao]
    ordem = {AVISO: 0, CERTO_NO_DIAGNOSTICO: 1, A_CONFERIR: 2}
    itens.sort(key=lambda i: ordem[i.estado])
    return FichaDoDiagnostico(nome=nome, itens=tuple(itens), zona_morta=zona,
                              procurando=procurando)


def resumo_do_diagnostico(ficha: FichaDoDiagnostico) -> str:
    n = len(ficha.avisos)
    if n:
        return "1 coisa pede atenção" if n == 1 else f"{n} coisas pedem atenção"
    return PROCURANDO if ficha.procurando else NADA_PEDE_ATENCAO


def texto_do_diagnostico(ficha: FichaDoDiagnostico) -> str:
    corpo = [f"{i.titulo}: {i.texto}" for i in ficha.itens]
    return "\n".join([f"{TITULO_DO_DIAGNOSTICO} · {ficha.nome}", resumo_do_diagnostico(ficha),
                      *corpo])


def _html_do_item(i: ItemDoDiagnostico) -> str:
    classe = {AVISO: "warn", CERTO_NO_DIAGNOSTICO: "ok", A_CONFERIR: "sem"}[i.estado]
    botao = ""
    if i.botao:
        verde = " verde" if i.gesto == "diagnostico-corrigir" else ""
        dica = f' data-dica="{_x(i.dica)}"' if i.dica else ""
        botao = (f'<button type="button" class="btn{verde}" data-gesto="{_x(i.gesto)}"{dica}>'
                 f"{_x(i.botao)}</button>")
    return (f'<div class="dg-l {classe}"><span class="dg-st">{ICONES_DO_DIAGNOSTICO[i.estado]}'
            f'</span><span class="dg-o"><b>{_x(i.titulo)}</b>'
            f'<span class="dg-t">{_x(i.texto)}</span></span>{botao}</div>')


def html_do_diagnostico_da_ficha(ficha: FichaDoDiagnostico | None) -> str:
    if ficha is None:
        return f'<div class="dg-resumo sem">{SEM_CONTROLE_NO_DIAGNOSTICO}</div>'
    classe = "" if ficha.avisos else (" sem" if ficha.procurando else " ok")
    partes = [f'<div class="dg-resumo{classe}">{_x(resumo_do_diagnostico(ficha))}</div>',
              *(_html_do_item(i) for i in ficha.avisos)]
    for estado, rotulo in GRUPOS_DO_DIAGNOSTICO:
        do_grupo = [i for i in ficha.itens if i.estado == estado]
        if do_grupo:
            partes.append(f'<div class="dg-sep">{rotulo}</div>')
            partes.extend(_html_do_item(i) for i in do_grupo)
    return "".join(partes)


def _o_examinado(ctx: Contexto) -> tuple[str, str, dict[str, Any]] | None:
    m = _DIAGNOSTICO
    if m is None:
        return None
    return next(((k, n, e) for k, n, e in _quem_se_testa(ctx) if _so_hex(m.uniq).lower() == k),
                None)


def _ficha_de_agora(ctx: Contexto, agora: float) -> FichaDoDiagnostico | None:
    examinado = _o_examinado(ctx)
    if examinado is None:
        return None
    uniq = str(examinado[2].get("uniq") or "")
    return ficha_do_diagnostico(
        _DIAGNOSTICO, examinado[2], examinado[1], agora, _zona_morta_de_agora(ctx, uniq),
        do_cartao=_o_cartao_de_agora(ctx, examinado[2]))


def _o_cartao_de_agora(ctx: Contexto, entrada: dict[str, Any]) -> tuple[ItemDoDiagnostico, ...]:
    uniq = str(entrada.get("uniq") or "")
    eu = next((m for m in ctx.mesa if str(m.get("uniq") or "") == uniq), {})
    st = ctx.state if isinstance(ctx.state, dict) else {}
    return itens_do_cartao(entrada, eu, st, _declaracao(), None)


def campos_do_diagnostico(ctx: Contexto, agora: float | None = None) -> dict[str, str]:
    agora = time.monotonic() if agora is None else agora
    examinado = _o_examinado(ctx)
    if examinado is not None:
        acumular_o_diagnostico(examinado[2], agora)
    opcoes = "".join(
        f'<option value="{_x(k)}"{" selected" if examinado and k == examinado[0] else ""}>'
        f"{_x(n)}</option>" for k, n, _ in _quem_se_testa(ctx))
    return {"diagnostico-quem": opcoes,
            "diagnostico-lista": html_do_diagnostico_da_ficha(_ficha_de_agora(ctx, agora))}


def entrada_do_ensaio_do_diagnostico() -> dict[str, Any]:
    return {"firmware": FIRMWARE_DO_ENSAIO, "transport": "usb", "battery_pct": 100,
            "battery_state": "carregando", "hz_movimento": 250.0, "haptica_alcanca": True,
            "lightbar_rgb": [255, 0, 0], "speaker": {"muted": False}}


def itens_do_cartao_do_ensaio() -> tuple[ItemDoDiagnostico, ItemDoDiagnostico]:
    from hefesto_dualsense4unix.app.actions.jogar import painel

    modo = next(str(ch.rotulo) for ch in painel.CHIPS_DA_ESCADA if ch.chave == "dualsense")
    return itens_do_cartao(entrada_do_ensaio_do_diagnostico(), {"mascara": "DualSense"}, {}, None,
                           modo)


def html_do_diagnostico(cena: dict[str, Any]) -> str:
    opcoes = _quem_recebe(cena)
    m, _ = medida_do_ensaio()
    ficha = ficha_do_diagnostico(m, entrada_do_ensaio_do_diagnostico(),
                                 opcoes[0][1] if opcoes else "", SEGUNDOS_DO_REPOUSO,
                                 do_cartao=itens_do_cartao_do_ensaio())
    quem = "".join(f'<option value="{_x(k)}"{" selected" if i == 0 else ""}>{_x(n)}</option>'
                   for i, (k, n) in enumerate(opcoes))
    return (
        '<div class="tela-nova" id="diagnostico" data-controle=""><div class="tn-cx dg-cx" '
        'role="dialog" '
        f'aria-modal="true" aria-label="{TITULO_DO_DIAGNOSTICO}"><div class="tn-topo">'
        f'<span class="tn-tit">{TITULO_DO_DIAGNOSTICO}</span>'
        '<select class="ac-quem" aria-label="Qual controle" data-gesto="diagnostico-quem" '
        f'data-campo="diagnostico-quem" data-hef-alvo="html">{quem}</select>'
        '<a class="tn-x" href="#" data-dica="Fechar">\u00d7</a></div>'
        '<div class="tn-corpo dg-corpo" data-campo="diagnostico-lista" data-hef-alvo="html">'
        f"{html_do_diagnostico_da_ficha(ficha)}</div>"
        '<div class="tn-rod dg-rod"><a class="btn" href="#testar-controle" '
        'data-gesto="testar-controle" data-dica="Aperte cada botão e mexa cada analógico, com o '
        'desenho acendendo">Testar à mão</a>'
        '<button type="button" class="btn" data-gesto="diagnostico-de-novo">Procurar de novo'
        '</button><button type="button" class="btn" data-gesto="diagnostico-copiar" '
        f'data-dica="{DICA_DO_COPIAR_O_DIAGNOSTICO}">Copiar o resultado</button></div>'
        "</div></div>")


def _uniq_do_diagnostico(ctx: Contexto) -> str:
    m = _DIAGNOSTICO
    if m is None or not ctx.por_uniq(m.uniq):
        raise RuntimeError("escolha um controle ligado no topo da janela")
    return m.uniq


@gesto("08-conexoes.html", "diagnostico")
def diagnostico(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    uniq = _uniq(o)
    if not uniq:
        raise ValueError("diagnostico: o clique não disse em qual controle")
    comecar_o_diagnostico(uniq)


@gesto("08-conexoes.html", "diagnostico-quem")
def diagnostico_quem(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    comecar_o_diagnostico(_o_controle_escolhido(ctx, str(o.get("valor") or "")))


@gesto("08-conexoes.html", "diagnostico-de-novo")
def diagnostico_de_novo(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    comecar_o_diagnostico(_uniq_do_diagnostico(ctx))


@gesto("08-conexoes.html", "diagnostico-corrigir", grava="perfil.analogicos.set")
def diagnostico_corrigir(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    uniq = _uniq_do_diagnostico(ctx)
    ficha = ficha_do_diagnostico(_DIAGNOSTICO, ctx.por_uniq(uniq), "", time.monotonic(),
                                 _zona_morta_de_agora(ctx, uniq))
    if ficha.zona_morta is None:
        raise RuntimeError("o desvio medido não pede zona morta")
    corpo = p.resultado("perfil.analogicos.set", zona_morta=ficha.zona_morta, uniq=uniq)
    if not isinstance(corpo, dict):
        raise RuntimeError("o Hefesto não respondeu; nada foi guardado")
    if corpo.get("status") != "ok":
        raise RuntimeError(str(corpo.get("motivo") or f"o Hefesto recusou: {corpo.get('status')}"))


@gesto("08-conexoes.html", "diagnostico-motores")
def diagnostico_motores(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    _vibrar_os_dois(_uniq_do_diagnostico(ctx), p)


@gesto("08-conexoes.html", "diagnostico-copiar",
       grava="põe o resultado do diagnóstico na área de transferência")
def diagnostico_copiar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    from hefesto_dualsense4unix.core import formas_do_endereco as _formas
    from hefesto_dualsense4unix.utils import area_de_transferencia

    uniq = _uniq_do_diagnostico(ctx)
    ficha = _ficha_de_agora(ctx, time.monotonic())
    if ficha is None:
        raise RuntimeError("escolha um controle ligado no topo da janela")
    ficha = _dataclasses.replace(ficha, nome=_nome_para_fora(ctx, uniq))
    texto = _formas.mascarar(texto_do_diagnostico(ficha), [uniq])
    if not area_de_transferencia.por(texto):
        raise RuntimeError("Não consegui usar a área de transferência.")


PONTE |= {"rumble_set_checked", "rumble_stop_checked", "rumble_passthrough"}
